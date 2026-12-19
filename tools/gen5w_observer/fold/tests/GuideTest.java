package io.c2nav.fold;
public final class GuideTest {
  static int total;
  static void check(String example,boolean cam,boolean turn,int speed,int distance){
    Guide g=new Guide();g.accept(example);
    if(g.camera!=cam||g.turn!=turn||g.speed!=speed||g.meters!=distance||g.label().contains("테스트도로"))
      throw new AssertionError("case "+(total+1));
    total++;
  }
  public static void main(String[] args){
    check("테스트도로 500m 앞 과속 단속 카메라 제한속도 60km/h",true,false,60,500);
    check("1.2km 후 구간단속 제한 속도 80 km/h",true,false,80,1200);
    check("300미터 앞 좌회전",false,true,-1,300);
    check("오후 6시 20분 60km/h",false,false,-1,-1);
    check("100m 앞 과속단속 현재 속도 50km/h",true,false,-1,100);
    check("과속단속 300m 500m",true,false,-1,-2);
    check("단속카메라 제한속도 60km/h 제한속도 80km/h",true,false,-2,-1);
    check("과속단속 제한속도 150km/h",true,false,-1,-1);
    check("도착 12분, 20km",false,false,-1,-1);
    check("1,200m 전방 우회전",false,true,-1,-1);
    check("카메라 매장 200m",false,false,-1,-1);
    check("다음 우회전 200m 과속단속",true,true,-1,200);
    if(!Guide.matches("navigation","arbitrary",123)||!Guide.matches("service","400_NAVIGATION",101)
        ||Guide.matches("service","400_NAVIGATION",102)||Guide.matches("service","other",101)
        ||Guide.matches(null,"400_NAVIGATION",101))throw new AssertionError("channel filter");
    total+=5;
    Guide display=new Guide();
    display.displayField("1.1km");display.displayField("1.1km");
    if(display.display!=1100||display.camera||display.meters!=-1)throw new AssertionError("display");
    display.displayField("900 m");
    if(display.display!=-2)throw new AssertionError("conflict");
    Guide speed=new Guide();speed.displayField("60km/h");
    if(speed.display!=-1)throw new AssertionError("speed");
    total+=3;
    System.out.println("guide parser cases passed: "+total);
  }
}
