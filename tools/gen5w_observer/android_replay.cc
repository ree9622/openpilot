// Offline ONNX Runtime CPU check. File inputs only; no vehicle or network APIs.
#include <onnxruntime_cxx_api.h>
#include <cstring>
#include <algorithm>
#include <string>
#include <chrono>
#include <cmath>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <vector>

long memoryKb(const char* key) {
  std::ifstream status("/proc/self/status");
  std::string name;
  while (status >> name) {
    if (name == key) {
      long value = -1;
      status >> value;
      return value;
    }
    std::getline(status, name);
  }
  return -1;
}

int main(int argc, char** argv) try {
  if (argc < 4 || argc > 6) throw std::runtime_error("model input.raw output.f32 [threads] [compact]");
  int threads = argc >= 5 ? std::stoi(argv[4]) : 2;
  if (threads < 1 || threads > 4) throw std::runtime_error("threads");
  std::ifstream input(argv[2], std::ios::binary);
  std::ofstream output(argv[3], std::ios::binary);
  if (!input || !output) throw std::runtime_error("file open");
  Ort::Env env(ORT_LOGGING_LEVEL_ERROR, "offline");
  Ort::SessionOptions opts;
  opts.SetIntraOpNumThreads(threads);
  if (argc==6) {
    if (std::string(argv[5])!="compact") throw std::runtime_error("mode");
    opts.DisableCpuMemArena();
  }
  Ort::Session session(env, argv[1], opts);
  Ort::AllocatorWithDefaultOptions alloc;
  const char* names[] = {"new_img","desire","traffic_convention","action_t","state_img_q","state_desire_q","state_feat_q"};
  const char* results[] = {"outputs","next_state_img_q","next_state_desire_q","next_state_feat_q"};
  std::vector<Ort::Value> tensors;
  auto add = [&](std::vector<int64_t> shape, bool bytes=false) {
    auto val = Ort::Value::CreateTensor(alloc, shape.data(), shape.size(),
              bytes ? ONNX_TENSOR_ELEMENT_DATA_TYPE_UINT8 : ONNX_TENSOR_ELEMENT_DATA_TYPE_FLOAT);
    std::memset(val.GetTensorMutableRawData(), 0, val.GetTensorTypeAndShapeInfo().GetElementCount()*(bytes ? 1 : 4));
    tensors.emplace_back(std::move(val));
  };
  add({2,6,128,256}, true);
  add({8});
  add({1,2});
  add({1,2});
  add({2,5,6,128,256}, true);
  add({132,1,8});
  add({128,1,512});
  tensors[2].GetTensorMutableData<float>()[0] = 1;
  auto delay = tensors[3].GetTensorMutableData<float>();
  delay[0] = .2f;
  delay[1] = .3f;
  int count = 0;
  double ms = 0;
  std::vector<double> times;
  while (input.peek() != EOF) {
    if (!input.read(static_cast<char*>(tensors[0].GetTensorMutableRawData()), 2*6*128*256))
      throw std::runtime_error("partial frame");
    auto start = std::chrono::steady_clock::now();
    auto out = session.Run(Ort::RunOptions{nullptr}, names, tensors.data(), 7, results, 4);
    times.push_back(std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-start).count());
    ms += times.back();
    auto info = out[0].GetTensorTypeAndShapeInfo();
    if (info.GetElementType() != ONNX_TENSOR_ELEMENT_DATA_TYPE_FLOAT || info.GetElementCount() != 2580)
      throw std::runtime_error("unexpected output");
    auto p = out[0].GetTensorData<float>();
    for (int i=0; i<2580; ++i) if (!std::isfinite(p[i])) throw std::runtime_error("non-finite");
    output.write(reinterpret_cast<const char*>(p), 2580*sizeof(float));
    for (int i=1; i<=3; ++i) tensors[i+3] = std::move(out[i]);
    ++count;
  }
  if (!count || !output.flush()) throw std::runtime_error("file error");
  if (times.size()>1) {
    std::sort(times.begin()+1,times.end());
    std::cout << "threads=" << threads << " first_ms=" << times[0] << " median_ms=" << times[times.size()/2]
              << " p95_ms=" << times[size_t(std::ceil(.95*(times.size()-1)))] << " ";
  }
  std::cout << "peak_kb=" << memoryKb("VmHWM:") << " rss_kb=" << memoryKb("VmRSS:") << " ";
  std::cout << "frames=" << count << " mean_ms=" << ms/count << std::endl;
  return 0;
} catch (const std::exception& e) {
  std::cerr << e.what() << std::endl;
  return 1;
}
