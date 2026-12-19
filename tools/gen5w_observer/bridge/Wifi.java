package io.c2nav.observer;

import android.app.Activity;
import android.content.*;
import android.graphics.Color;
import android.net.wifi.*;
import android.os.*;
import android.text.InputType;
import android.view.*;
import android.widget.*;
import java.util.*;

@SuppressWarnings("deprecation")
public final class Wifi extends Activity {
  WifiManager wifi;
  TextView state,note;
  EditText name,password;
  LinearLayout panel,results;
  final Handler handler=new Handler();
  boolean listening;
  int pending=-1;
  long deadline,enableUntil;
  boolean enablingSeen;
  String hotspot(){
    try{
      Intent i=registerReceiver(null,new IntentFilter("android.net.wifi.WIFI_AP_STATE_CHANGED"));
      int ap=i==null?-1:i.getIntExtra("wifi_state",-1);
      if(ap==13)return "핫스팟 켜짐";
      if(ap==11)return "핫스팟 꺼짐";
      if(ap==12)return "핫스팟 켜는 중";
      if(ap==10)return "핫스팟 끄는 중";
    }catch(RuntimeException ignored){}
    return "핫스팟 미확인";
  }
  void progress(int mode){
    if(enableUntil==0)return;
    if(mode==WifiManager.WIFI_STATE_ENABLED){
      enableUntil=0;note.setText("켜짐 확인  ·  검색을 눌러주세요.");return;
    }
    if(mode==WifiManager.WIFI_STATE_ENABLING)enablingSeen=true;
    long left=enableUntil-SystemClock.elapsedRealtime();
    if(left>0)note.setText("켜기 요청 접수  ·  상태 확인 중 "+((left+999)/1000)+"초");
    else{
      enableUntil=0;
      note.setText((enablingSeen?"켜는 중까지 확인":"켜짐 전환 미확인")+"  ·  15초 경과. 시스템 설정을 확인하세요.");
    }
  }
  final Runnable poll=new Runnable(){ public void run(){
    refresh();
    handler.postDelayed(this,1500);
  }};
  final BroadcastReceiver scan=new BroadcastReceiver(){ public void onReceive(Context c,Intent i){
    list();
  }};

  TextView label(String s,int color){
    TextView t=new TextView(this);
    t.setText(s);t.setTextSize(17);t.setTextColor(color);t.setBackgroundColor(Main.BG);
    t.setPadding(8,5,8,5);panel.addView(t);return t;
  }
  EditText field(String hint,boolean secret){
    EditText e=new EditText(this);
    e.setSingleLine(true);e.setHint(hint);e.setHintTextColor(0xffbbccdf);
    e.setInputType(InputType.TYPE_CLASS_TEXT|(secret?InputType.TYPE_TEXT_VARIATION_PASSWORD:InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS));
    e.setSaveEnabled(false);e.setTextColor(Main.WHITE);e.setBackgroundColor(0xff21354c);
    e.setPadding(12,10,12,10);e.setTextSize(18);
    LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-1,-2);
    lp.setMargins(0,4,0,4);panel.addView(e,lp);return e;
  }
  Button button(LinearLayout parent,String text,int color,final Runnable run){
    Button b=new Button(this);Main.style(b,color);b.setText(text);b.setAllCaps(false);
    b.setOnClickListener(new View.OnClickListener(){public void onClick(View v){
      try{run.run();}catch(RuntimeException e){note.setText("차량에서 요청을 거부했습니다. 설정을 확인하세요.");}
    }});
    parent.addView(b);return b;
  }
  void small(LinearLayout row,String text,Runnable run){
    Button b=button(row,text,0xff195985,run);
    LinearLayout.LayoutParams p=new LinearLayout.LayoutParams(0,-2,1);
    p.setMargins(3,4,3,4);b.setLayoutParams(p);
  }
  public void onCreate(Bundle saved){
    super.onCreate(saved);
    getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
    wifi=(WifiManager)getApplicationContext().getSystemService(WIFI_SERVICE);
    ScrollView scroll=new ScrollView(this);scroll.setBackgroundColor(Main.BG);
    panel=new LinearLayout(this);panel.setOrientation(LinearLayout.VERTICAL);
    panel.setPadding(16,8,16,16);panel.setBackgroundColor(Main.BG);scroll.addView(panel);
    state=label("와이파이 상태 확인 중",Main.ACCENT);
    note=label("정차 중 사용  ·  무선 폰 프로젝션이 끊길 수 있습니다.",Main.WHITE);
    LinearLayout row=new LinearLayout(this);panel.addView(row);
    small(row,"뒤로",new Runnable(){public void run(){finish();}});
    small(row,"와이파이 켜기",new Runnable(){public void run(){
      if(wifi.isWifiEnabled()){note.setText("이미 켜져 있습니다. 검색을 눌러주세요.");return;}
      if(enableUntil!=0)return;
      pending=-1;
      if(!wifi.setWifiEnabled(true)){note.setText("기기에서 켜기를 거부했습니다.");return;}
      enablingSeen=false;enableUntil=SystemClock.elapsedRealtime()+15000;refresh();
    }});
    small(row,"검색",new Runnable(){public void run(){search();}});
    small(row,"시스템 설정",new Runnable(){public void run(){
      try{startActivity(new Intent(android.provider.Settings.ACTION_WIFI_SETTINGS));}
      catch(ActivityNotFoundException e){note.setText("차량에서 와이파이 설정 화면을 제공하지 않습니다.");}
    }});
    panel.setFocusableInTouchMode(true);
    panel.requestFocus();
    name=field("핫스팟 이름 직접 입력 또는 아래 목록에서 선택",false);
    password=field("비밀번호  ·  저장된 망은 비워 두세요",true);
    button(panel,"핫스팟 연결",0xff126756,new Runnable(){public void run(){connect();}});
    label("새 망은 2.4기가헤르츠 · WPA2 권장  |  비밀번호는 차량 와이파이에 저장될 수 있습니다.",0xffc9d8ea);
    results=new LinearLayout(this);results.setOrientation(LinearLayout.VERTICAL);
    panel.addView(results);setContentView(scroll);
  }
  void refresh(){
    try{
      if(wifi==null){state.setText("와이파이 서비스 없음");return;}
      int mode=wifi.getWifiState();
      progress(mode);
      WifiInfo info=wifi.getConnectionInfo();
      int ip=info==null?0:info.getIpAddress();
      String addr=ip==0?"주소 없음":String.format(Locale.US,"%d.%d.%d.%d",ip&255,ip>>8&255,ip>>16&255,ip>>>24);
      String[] modes={"끄는 중","꺼짐","켜는 중","켜짐","미확인"};
      state.setText("와이파이 "+(mode>=0&&mode<5?modes[mode]:"미확인")+"   ·   "+addr+
        "   ·   "+hotspot());
      if(pending>=0){
        if(info!=null&&info.getNetworkId()==pending&&info.getSupplicantState()==SupplicantState.COMPLETED&&ip!=0){
          note.setText("연결됨  ·  네메시스의 무선 디버깅 주소를 확인하세요.");pending=-1;
        }else if(SystemClock.elapsedRealtime()>deadline){
          pending=-1;note.setText("연결 미확인  ·  핫스팟 모드, 암호와 주소 할당을 확인하세요.");
        }
      }
    }catch(RuntimeException e){state.setText("상태 읽기 제한");}
  }
  void search(){
    if(enableUntil!=0)return;
    if(!wifi.isWifiEnabled()){note.setText("와이파이를 먼저 켜주세요.");return;}
    if(Build.VERSION.SDK_INT>=23&&checkSelfPermission(android.Manifest.permission.ACCESS_COARSE_LOCATION)!=0){
      requestPermissions(new String[]{android.Manifest.permission.ACCESS_COARSE_LOCATION},7);return;
    }
    results.removeAllViews();
    note.setText(wifi.startScan()?"검색 요청됨  ·  목록이 비면 직접 입력하세요.":"검색 요청 거부  ·  직접 연결을 시도하세요.");
  }
  public void onRequestPermissionsResult(int code,String[] names,int[] grants){
    if(code==7&&grants.length>0&&grants[0]==0){
      try{search();}catch(RuntimeException e){note.setText("검색 제한");}
    }else note.setText("검색 권한 없음  ·  이름을 직접 입력하세요.");
  }
  void list(){
    try{
      List<ScanResult> found=wifi.getScanResults();
      results.removeAllViews();
      Set<String> seen=new HashSet<String>();
      if(found!=null)for(ScanResult r:found){
        final String s=r.SSID;
        if(s==null||s.length()==0||!seen.add(s))continue;
        button(results,s,0xff254562,new Runnable(){public void run(){name.setText(s);password.setText("");password.requestFocus();}});
      }
      if(pending<0)note.setText("검색 결과 "+seen.size()+"개  ·  목록을 누르거나 이름을 입력하세요.");
    }catch(RuntimeException e){note.setText("검색 결과 읽기 제한  ·  직접 입력하세요.");}
  }
  static String quote(String s){return "\""+s.replace("\\","\\\\").replace("\"","\\\"")+"\"";}
  void connect(){
    if(enableUntil!=0)return;
    if(!wifi.isWifiEnabled()){note.setText("와이파이를 먼저 켜주세요.");return;}
    String s=name.getText().toString(),pw=password.getText().toString();
    if(s.trim().isEmpty()||s.getBytes(java.nio.charset.StandardCharsets.UTF_8).length>32){note.setText("핫스팟 이름을 확인하세요.");return;}
    List<WifiConfiguration> saved=wifi.getConfiguredNetworks();
    if(saved==null){note.setText("저장된 망 조회 실패  ·  차량 와이파이 서비스 확인 필요");return;}
    int id=-1;
    for(WifiConfiguration c:saved)if(quote(s).equals(c.SSID)){id=c.networkId;break;}
    if(id>=0&&pw.length()!=0){note.setText("이미 저장된 망입니다. 암호를 비우면 기존 설정으로 연결합니다.");return;}
    if(id<0){
      if(!pw.matches("[ -~]{8,63}")){note.setText("새 망은 영문·숫자·기호 8~63자 암호를 입력하세요.");return;}
      WifiConfiguration c=new WifiConfiguration();
      c.SSID=quote(s);c.preSharedKey=quote(pw);
      c.allowedKeyManagement.set(WifiConfiguration.KeyMgmt.WPA_PSK);
      id=wifi.addNetwork(c);
    }
    password.setText("");
    if(id<0){note.setText("망 추가 실패  ·  차량 무선 서비스가 설정을 받지 못했습니다.");return;}
    if(!wifi.enableNetwork(id,true)){note.setText("연결 요청이 거부됐습니다.");return;}
    pending=id;deadline=SystemClock.elapsedRealtime()+25000;
    note.setText("연결 요청됨  ·  주소 할당 대기 중");
    refresh();
  }
  protected void onResume(){
    super.onResume();
    try{registerReceiver(scan,new IntentFilter(WifiManager.SCAN_RESULTS_AVAILABLE_ACTION));listening=true;}
    catch(RuntimeException e){note.setText("검색 알림 제한");}
    poll.run();
  }
  protected void onPause(){
    handler.removeCallbacks(poll);if(listening){unregisterReceiver(scan);listening=false;}
    super.onPause();
  }
}
