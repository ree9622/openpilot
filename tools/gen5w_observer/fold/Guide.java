package io.c2nav.fold;

import java.util.regex.*;
final class Guide {
  static boolean matches(String category,String channel,int id){
    return "navigation".equals(category)||("service".equals(category)&&id==101&&"400_NAVIGATION".equals(channel));
  }
  static final Pattern CAM=Pattern.compile("과속\\s*단속|구간\\s*단속|속도\\s*단속|단속\\s*카메라|과속\\s*카메라");
  static final Pattern LIMIT=Pattern.compile("(?:제한\\s*속도|속도\\s*제한)\\s*[:：]?\\s*(?:시속\\s*)?([1-9][0-9]{1,2})\\s*(?:km/h|㎞/h|kmh|킬로미터|킬로)(?![A-Za-z])",Pattern.CASE_INSENSITIVE);
  static final Pattern DIST=Pattern.compile("(?<![0-9.,-])([0-9]{1,4}(?:[.][0-9]{1,2})?)\\s*(km|m|㎞|미터)(?![/A-Za-z])",Pattern.CASE_INSENSITIVE);
  static final Pattern TURN=Pattern.compile("좌회전|우회전|유턴|직진|회전교차로|분기점|진출");
  boolean camera,turn,hasText;
  int speed=-1,meters=-1,display=-1;
  static int asMeters(Matcher m){
    String unit=m.group(2);
    int scale="km".equalsIgnoreCase(unit)||"㎞".equals(unit)?1000:1;
    return (int)Math.round(Double.parseDouble(m.group(1))*scale);
  }
  void displayField(CharSequence value){
    if(value==null||value.length()>1024)return;
    accept(value);
    Matcher m=DIST.matcher(value.toString().trim());
    if(!m.matches())return;
    int n=asMeters(m);
    if(n>0&&n<=1500000)display=(display==-1||display==n)?n:-2;
  }
  void accept(CharSequence value){
    if(value==null||value.length()==0||value.length()>1024)return;
    hasText=true;
    String s=value.toString();
    boolean c=CAM.matcher(s).find(),t=TURN.matcher(s).find();
    camera|=c;turn|=t;
    if(!(c||t))return;
    Matcher d=DIST.matcher(s);
    while(d.find()){
      int x=asMeters(d);
      if(x>0&&x<=30000)meters=meters==-1||meters==x?x:-2;
    }
    if(!c)return;
    Matcher l=LIMIT.matcher(s);
    while(l.find()){
      int x=Integer.parseInt(l.group(1));
      if(x>=20&&x<=130&&x%10==0)speed=speed==-1||speed==x?x:-2;
    }
  }
  String label(){
    String name=camera&&turn?"회전과 단속 문구 동시 표시":camera?"단속 문구":turn?"회전 안내":hasText?"안내 숫자 미확인":"읽을 수 있는 문구 없음";
    if(meters>0&&!(camera&&turn))name+="  ·  "+meters+"미터";
    if(display>0){
      if(!camera&&!turn)name="거리 표시 "+display+"미터  ·  용도 미확인";
      else if(display!=meters)name+="  ·  별도 표시 "+display+"미터";
    }else if(display==-2)name+="  ·  거리 표시 불일치";
    if(speed>0)name+="  ·  제한속도 후보 "+speed;
    return name;
  }
}
