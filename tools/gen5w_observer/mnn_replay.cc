// File-only benchmark. No camera, messaging, vehicle or control interfaces.
#include <MNN/Interpreter.hpp>
#include <MNN/Tensor.hpp>
#include <onnxruntime_cxx_api.h>
#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstring>
#include <fstream>
#include <iostream>
#include <memory>
#include <stdexcept>
#include <vector>
#ifdef __ANDROID__
#include <dlfcn.h>
#endif
using namespace MNN;
using Clock = std::chrono::steady_clock;

int main(int argc, char** argv) try {
  if (argc != 4) throw std::runtime_error("cpu|cl input.raw output.f32");
  const bool gpu = std::string(argv[1])=="cl";
  if (!gpu && std::string(argv[1])!="cpu") throw std::runtime_error("mode");
#ifdef __ANDROID__
  if (gpu && !dlopen("libMNN_CL.so", RTLD_NOW | RTLD_GLOBAL)) throw std::runtime_error(dlerror());
#endif
  std::ifstream input(argv[2], std::ios::binary);
  std::ofstream output(argv[3], std::ios::binary);
  if (!input || !output) throw std::runtime_error("file");
  std::unique_ptr<Interpreter> net(Interpreter::createFromFile("vision.mnn"));
  if (!net) throw std::runtime_error("model");
  ScheduleConfig cfg;
  cfg.type = gpu ? MNN_FORWARD_OPENCL : MNN_FORWARD_CPU;
  BackendConfig backend;
  backend.precision = BackendConfig::Precision_High;
  cfg.backendConfig = &backend;
  cfg.numThread = gpu ? int(MNN_GPU_TUNING_NONE | MNN_GPU_MEMORY_BUFFER) : 2;
  auto s = net->createSession(cfg);
  if (!s) throw std::runtime_error("session");
  int backends[4] = {-1,-1,-1,-1};
  if (!net->getSessionInfo(s, Interpreter::BACKENDS, backends) ||
      (gpu && backends[0] != MNN_FORWARD_OPENCL)) throw std::runtime_error("backend unavailable");
  auto in = net->getSessionInput(s, "div");
  auto out = net->getSessionOutput(s, "view_3");
  if (!in || !out) throw std::runtime_error("model interface");
  Tensor x(in, Tensor::CAFFE), features(out, Tensor::CAFFE);
  constexpr int plane=6*128*256, size=2*plane;
  if (x.size()!=size*2*4 || features.size()!=512*4) throw std::runtime_error("shape");
  Ort::Env env(ORT_LOGGING_LEVEL_ERROR,"offline");
  Ort::SessionOptions opts;
  opts.SetIntraOpNumThreads(2);
  Ort::Session policy(env, ORT_TSTR("policy.onnx"), opts);
  Ort::AllocatorWithDefaultOptions alloc;
  const char* names[]={"desire","traffic_convention","action_t","state_desire_q","state_feat_q","view_3"};
  const char* results[]={"outputs","next_state_desire_q","next_state_feat_q"};
  std::vector<Ort::Value> state;
  for(auto shape: std::vector<std::vector<int64_t>>{{8},{1,2},{1,2},{132,1,8},{128,1,512},{1,1,512}}) {
    auto val=Ort::Value::CreateTensor<float>(alloc,shape.data(),shape.size());
    std::memset(val.GetTensorMutableRawData(),0,val.GetTensorTypeAndShapeInfo().GetElementCount()*4);
    state.emplace_back(std::move(val));
  }
  state[1].GetTensorMutableData<float>()[0]=1;
  state[2].GetTensorMutableData<float>()[0]=.2f;
  state[2].GetTensorMutableData<float>()[1]=.3f;
  std::vector<unsigned char> frame(size), history(4*size);
  std::vector<double> times;
  int ops=0;
  while(input.peek()!=EOF) {
    if(!input.read(reinterpret_cast<char*>(frame.data()),size)) throw std::runtime_error("partial");
    auto begin=Clock::now();
    auto old=history.data()+times.size()%4*size;
    for(int c=0;c<2;++c) {
      auto p=x.host<float>()+c*size;
      for(int i=0;i<plane;++i) {
        p[i]=(old[c*plane+i]-127.5f)/63.75f;
        p[i+plane]=(frame[c*plane+i]-127.5f)/63.75f;
      }
    }
    std::memcpy(old,frame.data(),size);
    in->copyFromHostTensor(&x);
    ErrorCode err;
    if(times.empty()) {
      err=net->runSessionWithCallBack(s,
        [](const std::vector<Tensor*>&,const std::string&){return true;},
        [&](const std::vector<Tensor*>&,const std::string&){++ops;return true;},true);
    } else err=net->runSession(s);
    if(err!=NO_ERROR) throw std::runtime_error("vision");
    out->copyToHostTensor(&features);
    auto f=features.host<float>();
    if(!std::all_of(f,f+512,[](float v){return std::isfinite(v);}) ||
       std::all_of(f,f+512,[](float v){return v==0;})) throw std::runtime_error("invalid features");
    std::memcpy(state[5].GetTensorMutableRawData(),f,512*4);
    auto r=policy.Run(Ort::RunOptions{nullptr},names,state.data(),6,results,3);
    state[3]=std::move(r[1]);
    state[4]=std::move(r[2]);
    times.push_back(std::chrono::duration<double,std::milli>(Clock::now()-begin).count());
    if(r[0].GetTensorTypeAndShapeInfo().GetElementCount()!=2580) throw std::runtime_error("output");
    auto p=r[0].GetTensorData<float>();
    for(int i=0;i<2580;++i) if(!std::isfinite(p[i])) throw std::runtime_error("nonfinite");
    output.write(reinterpret_cast<const char*>(p),2580*4);
  }
  if(!output.flush() || times.size()<2) throw std::runtime_error("file error");
  std::sort(times.begin()+1,times.end());
  std::cout<<"backend="<<backends[0]<<" ops="<<ops<<" frames="<<times.size()<<" first_ms="<<times[0]
           <<" median_ms="<<times[times.size()/2]<<" p95_ms="<<times[size_t(std::ceil(.95*(times.size()-1)))]<<std::endl;
  return 0;
} catch(const std::exception& e) {
  std::cerr<<e.what()<<std::endl;
  return 1;
}
