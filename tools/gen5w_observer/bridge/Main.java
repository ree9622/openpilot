package io.c2nav.observer;

import android.app.Activity;
import android.os.Bundle;
import android.widget.*;
import android.view.*;
import java.io.*;
import java.net.*;
import java.security.MessageDigest;
import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;

/** User-started, foreground-only diagnostic. No privileged permissions. */
public final class Main extends Activity {
  private TextView status;
  private Button button;
  private volatile Thread active;
  private volatile Process reader;
  private final android.os.Handler ui=new android.os.Handler();
  private final Runnable timeout=new Runnable(){public void run(){stop("30분 진단 종료");}};

  static final int BG=0xff0b1827, WHITE=0xfff4f8ff, ACCENT=0xff75e6d3;
  static void style(Button b,int color){
    b.setTextColor(WHITE);b.setBackgroundColor(color);b.setTextSize(18);
    b.setPadding(15,10,15,10);
    LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-1,-2);
    lp.setMargins(0,6,0,6);
    b.setLayoutParams(lp);
  }
  TextView line(LinearLayout panel,String text,int size){
    TextView t=new TextView(this);
    t.setTextColor(WHITE);t.setBackgroundColor(BG);t.setText(text);t.setTextSize(size);t.setPadding(6,8,6,8);panel.addView(t);
    return t;
  }

  public void onCreate(Bundle bundle){
    super.onCreate(bundle);
    ScrollView scroll=new ScrollView(this);
    LinearLayout panel=new LinearLayout(this);
    panel.setOrientation(LinearLayout.VERTICAL);
    panel.setPadding(28,15,28,15);
    scroll.setBackgroundColor(BG);panel.setBackgroundColor(BG);scroll.addView(panel);
    line(panel,"콤마 내비 연결    /    정차 진단   1.1",26);
    line(panel,"수신기와 같은 무선망에서 연결 파일을 준비하세요.\n차량 제어 없음  ·  화면을 벗어나면 종료",17);
    Button wifi=new Button(this);
    style(wifi,0xff14568b);
    wifi.setText("와이파이 검색  ·  핫스팟 직접 연결");
    wifi.setOnClickListener(new View.OnClickListener(){public void onClick(View v){
      startActivity(new android.content.Intent(Main.this,Wifi.class));
    }});
    panel.addView(wifi);
    getExternalFilesDir(null);
    status=line(panel,"대기 중",19);
    status.setTextColor(ACCENT);
    button=new Button(this);style(button,0xff146459);
    button.setText("연결 확인 및 관측 시작");
    panel.addView(button);
    button.setOnClickListener(new View.OnClickListener(){public void onClick(View v){
      if(active!=null){stop("사용자 종료");return;}
      button.setText("종료");
      status.setText("수신기 확인 중");
      active=new Thread(new Runnable(){public void run(){observe();}});
      ui.postDelayed(timeout,1800000);
      active.start();
    }});
    setContentView(scroll);
  }

  protected void onPause(){stop("대기 중");super.onPause();}

  synchronized void stop(String text){
    ui.removeCallbacks(timeout);
    active=null;
    if(reader!=null){reader.destroy();reader=null;}
    status.setText(text);
    button.setText("연결 확인 및 관측 시작");
  }

  void show(final String message,final boolean done){
    final Thread owner=Thread.currentThread();
    ui.post(new Runnable(){public void run(){
      if(active!=owner)return;
      if(done)stop(message);else status.setText(message);
    }});
  }

  void handshake(DatagramSocket sock,Mac mac) throws Exception {
    byte[] hello=NavProbe.sign(mac,"obs1 "+System.currentTimeMillis()+" 1 ready");
    sock.send(new DatagramPacket(hello,hello.length));
    byte[] data=new byte[33];
    DatagramPacket reply=new DatagramPacket(data,33);
    sock.receive(reply);
    if(reply.getLength()!=32)throw new IOException();
    byte[] received=new byte[32];
    System.arraycopy(data,0,received,0,32);
    mac.update("ack ".getBytes("US-ASCII"));
    if(!MessageDigest.isEqual(mac.doFinal(hello),received))throw new IOException();
  }

  void observe(){
    DatagramSocket sock=null;
    Process child=null;
    try {
      File root=getExternalFilesDir(null);
      if(root==null){show("앱 저장 공간 없음",true);return;}
      File pair=new File(root,"nav-pair.txt");
      if(!pair.isFile()||pair.length()>100){show("연결 파일 없음  ·  수신기 설정이 필요합니다",true);return;}
      String host,key;
      try(BufferedReader br=new BufferedReader(new FileReader(pair))){
        host=br.readLine();key=br.readLine();
      }
      if(host==null||key==null||!key.matches("[0-9a-f]{64}")||
          !host.matches("(10\\.|192\\.168\\.|172\\.(1[6-9]|2[0-9]|3[01])\\.)[0-9.]+")||
          !host.matches("[0-9]{1,3}(\\.[0-9]{1,3}){3}"))throw new IOException();
      for(String part:host.split("\\."))if(Integer.parseInt(part)>255)throw new IOException();
      Mac mac=Mac.getInstance("HmacSHA256");
      mac.init(new SecretKeySpec(key.getBytes("US-ASCII"),"HmacSHA256"));
      sock=new DatagramSocket();
      sock.connect(InetAddress.getByName(host),39742);
      sock.setSoTimeout(2000);
      long seq=1;
      if(active!=Thread.currentThread())return;
      handshake(sock,mac);
      show("수신기 응답 확인  ·  순정 안내 미확인",false);
      synchronized(this){
        if(active!=Thread.currentThread())return;
        reader=child=new ProcessBuilder("/system/bin/logcat","-v","time","-b","main","-b","system",
                                      "ClusterService:V","HMG-API:V","*:S").redirectErrorStream(true).start();
      }
      BufferedReader in=new BufferedReader(new InputStreamReader(child.getInputStream(),"UTF-8"));
      long second=0;
      int count=0;
      String line;
      while(active==Thread.currentThread()&&(line=in.readLine())!=null){
        long now=System.currentTimeMillis();
        if(second!=now/1000){second=now/1000;count=0;}
        if(count>=25)continue;
        String data=NavProbe.sample(line,now);
        if(data==null)continue;
        count++;
        byte[] packet=NavProbe.sign(mac,"obs1 "+now+" "+(++seq)+" "+data);
        if(active!=Thread.currentThread())break;
        sock.send(new DatagramPacket(packet,packet.length));
        show("수신기 응답 확인  ·  순정 이벤트 송신 "+(seq-1)+"건",false);
      }
      show("안내 기록 읽기 종료  ·  접근 가능 여부 확인 필요",true);
    }catch(Exception e){
      show("연결 또는 읽기 실패  ·  수신기 재시작 후 주소와 시계를 확인하세요",true);
    }finally{
      if(sock!=null)sock.close();
      if(child!=null)child.destroy();
    }
  }
}
