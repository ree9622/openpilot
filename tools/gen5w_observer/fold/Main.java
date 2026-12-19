package io.c2nav.fold;

import android.app.*;
import android.os.*;
import android.widget.*;
import android.view.*;
import android.content.*;
import android.provider.Settings;
import android.graphics.Typeface;

public final class Main extends Activity {
  LinearLayout body;
  TextView link,counts,result;
  Button start;
  final Handler h=new Handler(Looper.getMainLooper());
  int dp(int n){return Math.round(n*getResources().getDisplayMetrics().density);}
  TextView label(String s,int size,int color){
    TextView v=new TextView(this);v.setText(s);v.setTextSize(size);v.setTextColor(color);
    v.setPadding(0,dp(7),0,dp(7));body.addView(v);return v;
  }
  Button button(String s,int color,View.OnClickListener action){
    Button b=new Button(this);b.setText(s);b.setTextColor(-1);b.setTextSize(17);
    b.setBackgroundColor(color);b.setOnClickListener(action);
    LinearLayout.LayoutParams p=new LinearLayout.LayoutParams(-1,-2);p.setMargins(0,dp(11),0,0);body.addView(b,p);return b;
  }
  void settings(){
    ComponentName c=new ComponentName(this,MapListener.class);
    try{startActivity(new Intent("android.settings.NOTIFICATION_LISTENER_DETAIL_SETTINGS")
      .putExtra("android.provider.extra.NOTIFICATION_LISTENER_COMPONENT_NAME",c.flattenToString()));}
    catch(ActivityNotFoundException ex){startActivity(new Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS));}
  }
  public void onCreate(Bundle b){
    super.onCreate(b);
    ScrollView page=new ScrollView(this);page.setBackgroundColor(0xff081928);
    body=new LinearLayout(this);body.setOrientation(1);body.setPadding(dp(22),dp(42),dp(22),dp(40));
    page.addView(body);setContentView(page);
    label("네이버 지도   /   정차 시험",15,0xff80ccff);
    label("지도 안내 진단",28,-1).setTypeface(Typeface.DEFAULT_BOLD);
    link=label("",17,0xff7cf1cd);
    counts=label("",17,-1);
    result=label("",16,0xffc2dcf1);
    button("알림 접근 설정 열기",0xff20496b,v->settings());
    start=button("30분 관찰 시작",0xff006558,v->{
      if(MapListener.until>SystemClock.elapsedRealtime())MapListener.until=0;
      else if(MapListener.connected)MapListener.begin();
      else settings();
      refresh();
    });
    button("관찰 종료 및 결과 지우기",0xff284055,v->{
      synchronized(MapListener.class){MapListener.begin();MapListener.until=0;}refresh();
    });
    label("알림 접근은 다른 앱까지 볼 수 있는 권한입니다. 이 앱은 네이버 지도 길 안내 알림만 분석합니다. 원문과 위치는 저장하지 않으며 인터넷 권한이 없습니다.",14,0xffabc5d8);
    label("관찰 시작 후 지도에서 자동차 안내를 시작하세요. 숫자는 진단용 후보입니다. 시험이 끝나면 알림 접근을 꺼주세요.",14,0xffabc5d8);
  }
  void refresh(){
    long now=SystemClock.elapsedRealtime(),left=MapListener.until-now;
    link.setText((MapListener.connected?"알림 접근 연결됨":"알림 접근 대기 중")+(left>0?"   ·   관찰 중 "+((left+59999)/60000)+"분 남음":"   ·   관찰 꺼짐"));
    counts.setText("지도 알림 "+MapListener.received+"건    길 안내 "+MapListener.nav+"건\n회전 문구 "+MapListener.turns+"건    단속 문구 "+MapListener.cameras+"건\n거리 표시 "+MapListener.displays+"건    값 변경 "+MapListener.changes+"회");
    result.setText(MapListener.last.isEmpty()?"새 안내를 기다립니다":("마지막 표본  ·  "+Math.max(0,(now-MapListener.latest)/1000)+"초 전\n"+MapListener.last));
    start.setText(left>0?"관찰 중지":"30분 관찰 시작");
  }
  final Runnable tick=new Runnable(){public void run(){refresh();h.postDelayed(this,1000);}};
  protected void onResume(){super.onResume();tick.run();}
  protected void onPause(){h.removeCallbacks(tick);super.onPause();}
}
