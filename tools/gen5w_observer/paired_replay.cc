// Standalone model replay. The only inputs are local model and YUV files.
#include <onnxruntime_cxx_api.h>
#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstring>
#include <fstream>
#include <future>
#include <iostream>
#include <stdexcept>
#include <vector>

using Clock = std::chrono::steady_clock;
constexpr size_t view = 6*128*256;
using Frame = std::vector<unsigned char>;

double ms(Clock::time_point start) {
  return std::chrono::duration<double,std::milli>(Clock::now()-start).count();
}

struct Result {
  double start, end;
  std::array<double,7> prob;
};

class Model {
  bool old;
  Ort::Session session{nullptr};
  Ort::AllocatorWithDefaultOptions alloc;
  std::vector<Ort::Value> inputs;
  std::vector<const char*> names, outputs;
  void add(const char* name, std::vector<int64_t> shape, bool bytes=false) {
    auto v=Ort::Value::CreateTensor(alloc,shape.data(),shape.size(),
              bytes ? ONNX_TENSOR_ELEMENT_DATA_TYPE_UINT8 : ONNX_TENSOR_ELEMENT_DATA_TYPE_FLOAT);
    std::memset(v.GetTensorMutableRawData(),0,v.GetTensorTypeAndShapeInfo().GetElementCount()*(bytes?1:4));
    names.push_back(name);
    inputs.emplace_back(std::move(v));
  }
public:
  Model(Ort::Env& env, bool legacy):old(legacy) {
    Ort::SessionOptions opts;
    opts.SetIntraOpNumThreads(1);
    opts.DisableCpuMemArena();
    session=Ort::Session(env,old?"c2.onnx":"fp.onnx",opts);
    if(old) {
      add("input_imgs",{1,12,128,256});
      add("big_input_imgs",{1,12,128,256});
      add("desire",{1,8});
      add("traffic_convention",{1,2});
      inputs.back().GetTensorMutableData<float>()[0]=1;
      add("initial_state",{1,512});
      outputs={"outputs"};
    } else {
      add("new_img",{2,6,128,256},true);
      add("desire",{8});
      add("traffic_convention",{1,2});
      inputs.back().GetTensorMutableData<float>()[0]=1;
      add("action_t",{1,2});
      auto delay=inputs.back().GetTensorMutableData<float>();
      delay[0]=.2f; delay[1]=.3f;
      add("state_img_q",{2,5,6,128,256},true);
      add("state_desire_q",{132,1,8});
      add("state_feat_q",{128,1,512});
      outputs={"outputs","next_state_img_q","next_state_desire_q","next_state_feat_q"};
    }
  }

  Result step(const Frame& frame, Clock::time_point t) {
    Result r{};
    if(old) {
      for(int c=0;c<2;c++) {
        auto p=inputs[c].GetTensorMutableData<float>();
        std::copy_n(p+view,view,p);
        std::copy_n(frame.data()+c*view,view,p+view);
      }
    } else std::memcpy(inputs[0].GetTensorMutableRawData(),frame.data(),frame.size());
    r.start=ms(t);
    auto v=session.Run(Ort::RunOptions{nullptr},names.data(),inputs.data(),inputs.size(),outputs.data(),outputs.size());
    r.end=ms(t);
    size_t width=old?6524:2580;
    auto info=v[0].GetTensorTypeAndShapeInfo();
    if(info.GetElementType()!=ONNX_TENSOR_ELEMENT_DATA_TYPE_FLOAT || info.GetElementCount()!=width)
      throw std::runtime_error("output layout");
    auto p=v[0].GetTensorData<float>();
    if(!std::all_of(p,p+width,[](float x){return std::isfinite(x);})) throw std::runtime_error("nonfinite");
    for(int i=0;i<7;i++) {
      int index=i<4?(old?5484:529)+2*i:(old?5857:2051)+i-4;
      r.prob[i]=1/(1+std::exp(-double(p[index])));
    }
    if(old) std::copy_n(p+6012,512,inputs[4].GetTensorMutableData<float>());
    else for(int i=1;i<=3;i++) inputs[3+i]=std::move(v[i]);
    return r;
  }
};

int main(int argc,char** argv) try {
  if(argc!=3) throw std::runtime_error("input.raw output.csv");
  std::ifstream in(argv[1],std::ios::binary);
  std::ofstream out(argv[2]);
  if(!in || !out) throw std::runtime_error("files");
  Ort::Env env(ORT_LOGGING_LEVEL_ERROR,"paired");
  Model old(env,true), modern(env,false);
  Frame image(2*view);
  out<<"frame,source_ms,c2_start_ms,c2_end_ms,new_start_ms,new_end_ms,overlap_ms,pair_ms";
  for(auto prefix:{"c2","new"}) for(auto col:{"outer_left","left","right","outer_right","lead0","lead2","lead4"})
    out<<","<<prefix<<"_"<<col;
  out<<"\n";
  int count=0;
  while(in.peek()!=EOF) {
    if(!in.read(reinterpret_cast<char*>(image.data()),image.size())) throw std::runtime_error("partial frame");
    auto start=Clock::now();
    auto f=std::async(std::launch::async,[&](){return old.step(image,start);});
    auto b=modern.step(image,start);
    auto a=f.get();
    double overlap=std::max(0.,std::min(a.end,b.end)-std::max(a.start,b.start));
    out<<count<<","<<count*50<<","<<a.start<<","<<a.end<<","<<b.start<<","<<b.end<<","<<overlap<<","<<ms(start);
    for(auto r:{a,b}) for(double p:r.prob) out<<","<<p;
    out<<"\n";
    ++count;
  }
  if(!count || !out.flush()) throw std::runtime_error("file error");
  std::cout<<"frames="<<count<<std::endl;
  return 0;
} catch(const std::exception& e) {
  std::cerr<<e.what()<<std::endl;
  return 1;
}
