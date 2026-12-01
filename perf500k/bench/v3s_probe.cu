// v3s_probe.cu - what a kernel launch and a GPU-to-CPU handshake cost on this PC, and what busy worker threads do
// to them. No model is loaded; the GPU is used for a few hundred milliseconds in total.
//
//   nvcc -O3 -arch=sm_86 -o v3s_probe.exe v3s_probe.cu
//
// It mimics the engine's doorbell: a kernel writes a word into pinned memory (system fence), the host thread
// polls it, computes, and writes the acknowledgement; the next kernel polls the acknowledgement every 0.5 us.
#include <cstdio>
#include <cstdlib>
#include <cstdint>
#include <atomic>
#include <chrono>
#include <thread>
#include <vector>
#include <windows.h>
#include <immintrin.h>
#include <cuda_runtime.h>

#define CK(x) do { cudaError_t e_ = (x); if (e_ != cudaSuccess) { printf("CUDA error %s at %d\n", cudaGetErrorString(e_), __LINE__); exit(1); } } while (0)
using clk = std::chrono::steady_clock;
static double us(clk::duration d) { return std::chrono::duration<double, std::micro>(d).count(); }
static void burn(double us_) { auto t = clk::now(); while (us(clk::now() - t) < us_) _mm_pause(); }
__device__ __forceinline__ unsigned long long gtimer() { unsigned long long t; asm volatile("mov.u64 %0, %%globaltimer;" : "=l"(t)); return t; }

__global__ void k_tiny(float* out) { if (threadIdx.x == 0 && blockIdx.x == 0) out[0] += 1.f; }

__global__ void k_read(const float4* __restrict__ in, float* out, size_t n4) {
    float s = 0.f;
    for (size_t i = blockIdx.x * blockDim.x + threadIdx.x; i < n4; i += (size_t) gridDim.x * blockDim.x) {
        float4 v = in[i]; s += v.x + v.y + v.z + v.w;
    }
    if (threadIdx.x == 0 && blockIdx.x == 0) out[0] += s;
}

__global__ void k_flag(volatile uint32_t* flag, uint32_t v) {
    if (threadIdx.x == 0 && blockIdx.x == 0) { __threadfence_system(); *flag = v; }
}
__global__ void k_wait(volatile uint32_t* ack, uint32_t v, unsigned long long* t) {
    if (threadIdx.x == 0 && blockIdx.x == 0) {
        unsigned long long t0 = gtimer(), n = 0;
        while (*ack != v) { __nanosleep(500); ++n; }
        atomicAdd(t, gtimer() - t0); atomicAdd(t + 1, n);
    }
}

// ---- NVML through the DLL: clocks, power, temperature
struct Nvml {
    int (*init)(); int (*shutdown)(); int (*handle)(unsigned, void**); int (*temp)(void*, int, unsigned*);
    int (*power)(void*, unsigned*); int (*clock)(void*, int, unsigned*); int (*limit)(void*, unsigned*); void* h = nullptr; bool ok = false;
    Nvml() {
        HMODULE m = LoadLibraryA("nvml.dll"); if (!m) return;
        init = (int (*)())GetProcAddress(m, "nvmlInit"); handle = (int (*)(unsigned, void**))GetProcAddress(m, "nvmlDeviceGetHandleByIndex");
        temp = (int (*)(void*, int, unsigned*))GetProcAddress(m, "nvmlDeviceGetTemperature"); power = (int (*)(void*, unsigned*))GetProcAddress(m, "nvmlDeviceGetPowerUsage");
        clock = (int (*)(void*, int, unsigned*))GetProcAddress(m, "nvmlDeviceGetClockInfo"); limit = (int (*)(void*, unsigned*))GetProcAddress(m, "nvmlDeviceGetEnforcedPowerLimit");
        if (!init || !handle || init() != 0 || handle(0, &h) != 0) return; ok = true;
    }
    void show(const char* when) {
        if (!ok) return; unsigned t = 0, p = 0, c = 0, mm = 0, l = 0;
        temp(h, 0, &t); power(h, &p); clock(h, 1, &c); clock(h, 4, &mm); limit(h, &l);
        printf("      [%s] GPU %u C, %.1f W of %.0f W, graphics clock %u MHz, memory clock %u MHz\n", when, t, p / 1000.0, l / 1000.0, c, mm);
    }
};

// ---- worker threads like the engine's CPU experts: streams of 16 MB through a dot product
void worker(std::atomic<bool>* stop, int priority, DWORD_PTR mask, int id) {
    if (mask) SetThreadAffinityMask(GetCurrentThread(), mask);
    if (priority) SetThreadPriority(GetCurrentThread(), priority);
    const size_t n = 2u << 20; std::vector<float> a(n, 1.0f + id * 1e-3f), b(n, 0.999f); float s = 0.f;
    while (!stop->load(std::memory_order_relaxed)) {
        float acc = 0.f; for (size_t i = 0; i < n; ++i) acc += a[i] * b[i]; s += acc; if (s > 1e30f) s = 0.f;
    }
}

struct Result { double cpu_launch_us, gpu_launch_us, read2_us, read27_us, hs0_us, hs120_us, hs0_wait_us, hs120_wait_us, base0_us, base120_us; };

int main(int argc, char** argv) {
    const int quick = argc > 1 && atoi(argv[1]) == 1;
    Nvml nv;
    float* out; CK(cudaMalloc(&out, 256));
    double r0_cpu = 0;
    const size_t BYTES = 27500000, n4 = BYTES / 16;
    float4* buf; CK(cudaMalloc(&buf, n4 * 16)); CK(cudaMemset(buf, 1, n4 * 16));
    volatile uint32_t *flag, *ack; CK(cudaHostAlloc((void**)&flag, 4096, cudaHostAllocDefault)); CK(cudaHostAlloc((void**)&ack, 4096, cudaHostAllocDefault));
    *flag = 0; *ack = 0; ack[8] = 0;
    unsigned long long* dt; CK(cudaMalloc(&dt, 64));
    cudaEvent_t e0, e1; CK(cudaEventCreate(&e0)); CK(cudaEventCreate(&e1));
    float ms = 0.f;
    size_t freem = 0, totalm = 0; CK(cudaMemGetInfo(&freem, &totalm));
    printf("GPU memory: free %zu MiB of %zu MiB (the live server is running beside this probe)\n", freem >> 20, totalm >> 20);
    for (int i = 0; i < 300; ++i) k_read<<<132, 256>>>(buf, out, n4);      // warm-up: clocks and paths
    CK(cudaDeviceSynchronize());
    nv.show("after warm-up");

    struct Scenario { const char* name; int workers; int wprio; int mprio; DWORD_PTR wmask; DWORD_PTR mmask; };
    const Scenario sc[] = {
        {"no worker threads", 0, 0, 0, 0, 0},
        {"11 workers, normal priority, free cores", 11, 0, 0, 0, 0},
        {"11 workers below normal, main above normal", 11, THREAD_PRIORITY_BELOW_NORMAL, THREAD_PRIORITY_ABOVE_NORMAL, 0, 0},
        {"11 workers below normal kept off CPUs 0-1, main above normal on CPU 0", 11, THREAD_PRIORITY_BELOW_NORMAL, THREAD_PRIORITY_HIGHEST,
         0xFFFC, 0x1},
        {"6 workers, normal priority, free cores", 6, 0, 0, 0, 0},
    };
    const int nsc = quick ? 2 : 5;
    for (int s = 0; s < nsc; ++s) {
        const Scenario& S = sc[s];
        std::atomic<bool> stop(false); std::vector<std::thread> th;
        DWORD_PTR oldmask = 0; int oldprio = 0;
        if (S.mmask) { oldmask = SetThreadAffinityMask(GetCurrentThread(), S.mmask); }
        if (S.mprio) { oldprio = GetThreadPriority(GetCurrentThread()); SetThreadPriority(GetCurrentThread(), S.mprio); }
        for (int i = 0; i < S.workers; ++i) th.emplace_back(worker, &stop, S.wprio, S.wmask, i);
        std::this_thread::sleep_for(std::chrono::milliseconds(700));        // let the workers get going
        Result r = {};
        // 1. launches without waiting: what the CPU pays per launch, and what the GPU takes per tiny kernel
        const int NL = 20000;
        auto t0 = clk::now(); for (int i = 0; i < NL; ++i) k_tiny<<<1, 32>>>(out); auto t1 = clk::now();
        CK(cudaEventRecord(e0)); for (int i = 0; i < NL; ++i) k_tiny<<<1, 32>>>(out); CK(cudaEventRecord(e1)); CK(cudaEventSynchronize(e1));
        r.cpu_launch_us = us(t1 - t0) / NL; CK(cudaEventElapsedTime(&ms, e0, e1)); r.gpu_launch_us = ms * 1000.0 / NL;
        if (s == 0) r0_cpu = r.cpu_launch_us;
        // 2. a stream of kernels that read 2 MB, then 27.5 MB (about one layer's attention weights)
        CK(cudaEventRecord(e0)); for (int i = 0; i < 4000; ++i) k_read<<<132, 256>>>(buf, out, 131072); CK(cudaEventRecord(e1)); CK(cudaEventSynchronize(e1));
        CK(cudaEventElapsedTime(&ms, e0, e1)); r.read2_us = ms * 1000.0 / 4000;
        CK(cudaEventRecord(e0)); for (int i = 0; i < 1500; ++i) k_read<<<132, 256>>>(buf, out, n4); CK(cudaEventRecord(e1)); CK(cudaEventSynchronize(e1));
        CK(cudaEventElapsedTime(&ms, e0, e1)); r.read27_us = ms * 1000.0 / 1500;
        // 3. the doorbell: two kernels, the host waits for the first, computes, acknowledges; the second polls
        const int NH = quick ? 600 : 2000;
        for (int pass = 0; pass < 2; ++pass) {
            const double compute = pass ? 120.0 : 0.0; CK(cudaMemset(dt, 0, 64)); CK(cudaDeviceSynchronize());
            t0 = clk::now();
            for (int i = 1; i <= NH; ++i) {
                k_flag<<<1, 32>>>(flag, (uint32_t)i); k_wait<<<1, 32>>>(ack, (uint32_t)i, dt);
                while (*flag != (uint32_t)i) _mm_pause();
                if (compute) burn(compute);
                *ack = (uint32_t)i;
            }
            CK(cudaDeviceSynchronize()); t1 = clk::now();
            unsigned long long h[2]; CK(cudaMemcpy(h, dt, 16, cudaMemcpyDeviceToHost));
            if (pass) { r.hs120_us = us(t1 - t0) / NH; r.hs120_wait_us = h[0] / 1000.0 / NH; } else { r.hs0_us = us(t1 - t0) / NH; r.hs0_wait_us = h[0] / 1000.0 / NH; }
        }
        // 4. the same loop without the doorbell (two tiny kernels and the compute): the floor of the host side
        for (int pass = 0; pass < 2; ++pass) {
            const double compute = pass ? 120.0 : 0.0; CK(cudaDeviceSynchronize()); t0 = clk::now();
            for (int i = 1; i <= NH; ++i) { k_tiny<<<1, 32>>>(out); k_tiny<<<1, 32>>>(out); if (compute) burn(compute); }
            CK(cudaDeviceSynchronize()); t1 = clk::now();
            if (pass) r.base120_us = us(t1 - t0) / NH; else r.base0_us = us(t1 - t0) / NH;
        }
        nv.show("during");
        stop = true; for (auto& x : th) x.join();
        if (oldmask) SetThreadAffinityMask(GetCurrentThread(), oldmask);
        if (S.mprio) SetThreadPriority(GetCurrentThread(), oldprio);
        printf("=== %s ===\n", S.name);
        printf("      launch cost on the CPU %.2f us; the GPU takes %.2f us per tiny kernel back to back\n", r.cpu_launch_us, r.gpu_launch_us);
        printf("      per kernel that reads 2 MB: %.2f us (%.0f GB/s);  that reads 27.5 MB: %.2f us (%.0f GB/s)\n", r.read2_us, 2e3 / r.read2_us, r.read27_us, 27500.0 / r.read27_us);
        printf("      doorbell round trip, no CPU compute: %.2f us (GPU kernel waits %.2f us); with 120 us of CPU compute: %.2f us (waits %.2f us)\n",
               r.hs0_us, r.hs0_wait_us, r.hs120_us, r.hs120_wait_us);
        printf("      same loop without the doorbell: no compute %.2f us; with 120 us of compute %.2f us\n", r.base0_us, r.base120_us);
    }
    nv.show("at the end");

    // 5. the other CUDA calls the engine makes per layer, and whether two threads launch faster than one
    std::atomic<bool> go(false), done(false);
    const int NA = 20000;
    auto t0 = clk::now(); auto t1 = t0;
    cudaStream_t s2; CK(cudaStreamCreate(&s2)); cudaEvent_t ev; CK(cudaEventCreateWithFlags(&ev, cudaEventDisableTiming));
    char* smallbuf; CK(cudaMalloc(&smallbuf, 16384)); CK(cudaMemset(smallbuf, 0, 16384));
    CK(cudaEventRecord(ev)); CK(cudaEventSynchronize(ev));
    t0 = clk::now(); for (int i = 0; i < NA; ++i) cudaEventQuery(ev); t1 = clk::now(); const double q_us = us(t1 - t0) / NA;
    t0 = clk::now(); for (int i = 0; i < NA; ++i) cudaEventRecord(ev); t1 = clk::now(); const double rec_us = us(t1 - t0) / NA; CK(cudaEventSynchronize(ev));
    t0 = clk::now(); for (int i = 0; i < NA; ++i) cudaMemsetAsync(smallbuf, 0, 9216); t1 = clk::now(); const double set_us = us(t1 - t0) / NA; CK(cudaDeviceSynchronize());
    t0 = clk::now(); for (int i = 0; i < NA; ++i) cudaStreamQuery(0); t1 = clk::now(); const double sq_us = us(t1 - t0) / NA;
    float hostx[16]; t0 = clk::now(); for (int i = 0; i < NA; ++i) cudaMemcpyAsync(hostx, out, 64, cudaMemcpyDeviceToHost); t1 = clk::now(); const double cp_us = us(t1 - t0) / NA; CK(cudaDeviceSynchronize());
    std::thread second([&] {
        while (!go.load()) _mm_pause();
        for (int i = 0; i < NA; ++i) k_tiny<<<1, 32, 0, s2>>>(out);
        done = true;
    });
    t0 = clk::now(); go = true;
    for (int i = 0; i < NA; ++i) k_tiny<<<1, 32>>>(out);
    while (!done.load()) _mm_pause();
    t1 = clk::now(); CK(cudaDeviceSynchronize());
    const double two_us = us(t1 - t0) / (2 * NA);
    second.join();
    printf("=== other calls on the CPU, and two threads that launch ===\n");
    printf("      cudaEventQuery %.2f us, cudaEventRecord %.2f us, cudaMemsetAsync of 9 KB %.2f us, cudaStreamQuery %.2f us, a 64-byte copy to the host %.2f us\n",
           q_us, rec_us, set_us, sq_us, cp_us);
    printf("      two threads, each launching its own stream: %.2f us per launch in total (one thread: about %.2f)\n", two_us, r0_cpu);
    nv.show("at the very end");
    CK(cudaFree(out)); CK(cudaFree(buf)); CK(cudaFree(dt)); CK(cudaFreeHost((void*)flag)); CK(cudaFreeHost((void*)ack));
    return 0;
}
