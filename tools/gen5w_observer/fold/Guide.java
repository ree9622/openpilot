package io.c2nav.fold;

import java.util.regex.*;
final class Guide {
  static final Pattern CAM=Pattern.compile("과속\\s*단속|구간\\s*단속|속도\\s*단속|단속\\s*카메라|과속\\s*카메라");
  static final Pattern LIMIT=Pattern.compile("(?:제한\\s*속도|속도\\s*제한)\\s*[:：]?\\s*(?:시속\\s*)?([1-9][0-9]{1,2})\\s*(?:km/h|㎞/h|kmh|킬로미터|킬로)(?![A-Za-z])",Pattern.CASE_INSENSITIVE);
  static final Pattern DIST=Pattern.compile("(?<![0-9.,-])([0-9]{1,4}(?:[.][0-9]{1,2})?)\\s*(km|m|㎞|미터)(?![/A-Za-z])",Pattern.CASE_INSENSITIVE);
  static final Pattern TURN=Pattern.compile("좌회전|우회전|유턴|직진|회전교차로|분기점|진출");
  boolean camera,turn,hasText;
  int speed=-1,meters=-1;
  void accept(CharSequence value){
    if(value==null||value.length()==0||value.length()>1024)return;
    hasText=true;
    String s=value.toString();
    boolean c=CAM.matcher(s).find(),t=TURN.matcher(s).find();
    camera|=c;turn|=t;
    if(!(c||t))return;
    Matcher d=DIST.matcher(s);
    while(d.find()){
      int x=(int)Math.round(Double.parseDouble(d.group(1))*(d.group(2).length()==2&&!d.group(2).equals("미터")||d.group(2).equals("㎞")?1000:1));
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
    if(speed>0)name+="  ·  제한속도 후보 "+speed;
    return name;
  }
}
