package br.com.jh.bridge;

import android.Manifest;
import android.app.*;
import android.content.*;
import android.content.pm.PackageManager;
import android.graphics.Typeface;
import android.hardware.biometrics.*;
import android.net.*;
import android.os.*;
import android.view.*;
import android.widget.*;
import android.animation.ValueAnimator;
import java.io.*;
import java.math.*;
import java.text.*;
import java.time.*;
import java.util.*;
import java.util.concurrent.*;
import javax.net.ssl.SSLException;
import org.json.*;

public final class Main extends Activity {
    static final int PAPER=0xfff7f6f0,GREEN=0xff25483b,INK=0xff252b28,MUTED=0xff505e55;
    final Handler ui=new Handler(Looper.getMainLooper());
    final ExecutorService io=Executors.newSingleThreadExecutor();
    final Runnable recurring=()->syncNow();
    final Locale pt=Locale.forLanguageTag("pt-BR");
    final String[] pages={"Início","Finanças","Análise","Arquivos","Mais"};
    Vault vault;
    Scanner scanner;
    Transfers files;
    Uri selected;
    LinearLayout body;
    ScrollView scroll;
    JSONObject route,cache,data,queue;
    int tab, retries, count=12;
    volatile int epoch;
    volatile boolean active;
    boolean busy,hidden,animating,asking,stopped;
    String status="Não configurado";
    CancellationSignal signal;

    boolean firstStart;
    final class Intro extends View {
        final android.graphics.Paint paint=new android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG);
        final android.graphics.Path arc=new android.graphics.Path();
        final ValueAnimator timeline=ValueAnimator.ofFloat(0,1);
        final int session=epoch;
        float time;
        boolean ended;
        Intro(){
            super(Main.this);
            setBackgroundColor(GREEN);
            setContentDescription("JH Bridge. Toque para pular a abertura.");
            setOnClickListener(v->complete());
            timeline.setDuration(1350);
            timeline.setInterpolator(new android.view.animation.LinearInterpolator());
            timeline.addUpdateListener(a->{
                time=(float)a.getAnimatedValue();invalidate();
                if(time>=1)complete();
            });
        }
        void complete(){
            if(ended)return;
            ended=true;timeline.cancel();
            if(active && session==epoch && !vault.open()){locked();unlock();}
        }
        protected void onDetachedFromWindow(){timeline.cancel();super.onDetachedFromWindow();}
        float ease(float start,float end){
            float t=Math.max(0,Math.min(1,(time-start)/(end-start)));
            return t*t*(3-2*t);
        }
        protected void onDraw(android.graphics.Canvas c){
            c.translate(getWidth()/2f,getHeight()/2f);
            float unit=Math.min(getResources().getDisplayMetrics().density,Math.min(getWidth()/292f,getHeight()/224f));
            c.scale(unit,unit);
            c.translate(0,-26-6*ease(.75f,1));
            paint.setStrokeCap(android.graphics.Paint.Cap.ROUND);
            paint.setStrokeWidth(4);paint.setColor(PAPER);
            float span=57*ease(0,.28f), rise=18*ease(.14f,.34f);
            c.drawLine(-span,0,span,0,paint);
            for(int x:new int[]{-41,41})c.drawLine(x,0,x,rise,paint);
            float t=ease(.17f,.57f);
            arc.reset();arc.moveTo(-41,0);
            arc.quadTo(-41+41*t,-72*t,-41+82*t,-144*t*(1-t));
            paint.setStyle(android.graphics.Paint.Style.STROKE);c.drawPath(arc,paint);
            paint.setStyle(android.graphics.Paint.Style.FILL);paint.setColor(0xfff1c073);
            c.drawCircle(0,-55+19*ease(.22f,.58f),7*ease(.32f,.53f),paint);
            paint.setTextAlign(android.graphics.Paint.Align.CENTER);
            float a=ease(.29f,.56f);
            paint.setColor(PAPER);paint.setAlpha((int)(255*a));
            paint.setTypeface(Typeface.create(Typeface.SERIF,Typeface.BOLD));paint.setTextSize(35);
            c.drawText("JH Bridge",0,63-10*a,paint);
            a=ease(.44f,.72f);
            paint.setTypeface(Typeface.DEFAULT);paint.setColor(0xffd1dfcf);paint.setAlpha((int)(255*a));
            paint.setTextSize(15);c.drawText("Seu trabalho, mais claro.",0,88-8*a,paint);
        }
    }
    public void onCreate(Bundle saved){
        super.onCreate(saved);firstStart=saved==null;
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
        getWindow().setStatusBarColor(PAPER);
        try{vault=new Vault(this);files=new Transfers(vault);}
        catch(Exception e){notice("Armazenamento protegido indisponível.");finish();}
    }
    public void onStart(){
        super.onStart();active=true;
        if(vault!=null && !vault.open()){
            if(firstStart && ValueAnimator.areAnimatorsEnabled()){
                firstStart=false;
                Intro intro=new Intro();setContentView(intro);intro.timeline.start();
            }else {firstStart=false;locked();unlock();}
        }
    }
    public void onStop(){
        active=false;epoch++;
        ui.removeCallbacks(recurring);
        if(scanner!=null){scanner.stop();scanner=null;}
        if(signal!=null)signal.cancel();
        asking=false;
        if(vault!=null)vault.lock();
        route=cache=data=queue=null;busy=false;tab=0;stopped=false;retries=0;
        locked();
        super.onStop();
    }
    public void onDestroy(){io.shutdownNow();super.onDestroy();}
    void notice(String message){Toast.makeText(this,message,Toast.LENGTH_LONG).show();}
    void locked(){
        frame(false);
        title("Seu painel privado");
        note("Use a biometria ou o bloqueio de tela do Android para consultar os dados deste aparelho.");
        action("Desbloquear",this::unlock);
        action("Apagar dados locais",this::forget);
    }
    void unlock(){
        if(asking || vault==null)return;
        try {
            int modes=BiometricManager.Authenticators.BIOMETRIC_STRONG|BiometricManager.Authenticators.DEVICE_CREDENTIAL;
            BiometricPrompt prompt=new BiometricPrompt.Builder(this).setTitle("Abrir JH Bridge")
                .setSubtitle("Confirme sua identidade neste aparelho").setAllowedAuthenticators(modes).build();
            signal=new CancellationSignal();
            asking=true;
            int session=epoch;
            prompt.authenticate(new BiometricPrompt.CryptoObject(vault.challenge()),signal,getMainExecutor(),
                new BiometricPrompt.AuthenticationCallback(){
                    public void onAuthenticationError(int n,CharSequence why){
                        asking=false;if(active)notice("Desbloqueio não concluído. Confira o bloqueio de tela.");
                    }
                    public void onAuthenticationSucceeded(BiometricPrompt.AuthenticationResult r){
                        asking=false;
                        if(!active || session!=epoch)return;
                        try{
                            vault.unlock(r.getCryptoObject().getCipher());
                            route=vault.get("route");queue=vault.get("queue");
                            try { cache=vault.get("snapshot");data=Snapshot.parse(cache.optJSONObject("raw")==null?
                                    new JSONObject():cache.getJSONObject("raw"));}
                            catch(Exception corrupt){cache=new JSONObject();data=new JSONObject();
                                notice("Cópia local inválida. É preciso sincronizar novamente.");}
                            status=paired()?"Pareado":"Não configurado";
                            if(selected!=null && paired()){tab=3;enqueue();}
                            else {home();syncNow();}
                        }catch(Exception e){vault.lock();locked();notice("Não foi possível abrir os dados protegidos.");}
                    }
                });
        }catch(Exception e){asking=false;notice("Configure o bloqueio de tela seguro do Android e tente outra vez.");}
    }
    boolean paired(){return route!=null && route.has("device");}
    void forget(){
        if(busy || asking)return;
        new AlertDialog.Builder(this).setTitle("Apagar os dados do aparelho?")
            .setMessage("Remove o vínculo, a cópia offline e os envios pendentes. Revogue o aparelho também no computador.")
            .setNegativeButton("Voltar",null).setPositiveButton("Apagar",(d,w)->{
                try{vault.clear();Reminder.schedule(this,false);finish();}
                catch(Exception e){notice("Não foi possível concluir. Confira o armazenamento do aplicativo.");}
            }).show();
    }
    void scan(){
        if(checkSelfPermission(Manifest.permission.CAMERA)!=PackageManager.PERMISSION_GRANTED)
            requestPermissions(new String[]{Manifest.permission.CAMERA},21);
        else scanner=new Scanner(this);
    }
    public void onRequestPermissionsResult(int request,String[] names,int[] result){
        super.onRequestPermissionsResult(request,names,result);
        if(result.length<1 || result[0]!=PackageManager.PERMISSION_GRANTED) {notice("Permissão não concedida.");return;}
        if(request==21 && vault.open())scan();
        if(request==22 && queue!=null)Reminder.schedule(this,hasPending(queue));
    }
    public void onBackPressed(){
        if(scanner!=null){scanner.stop();scanner=null;home();}
        else if(tab!=0){tab=0;home();}
        else super.onBackPressed();
    }

    interface Operation {void execute(int session)throws Exception;}
    void post(int session,Runnable task){ui.post(()->{if(active && session==epoch && vault.open())task.run();});}
    void progress(int session,String text){post(session,()->{status=text;home();});}
    void runTask(String message,Operation op){
        if(busy || !active || !vault.open())return;
        busy=true;status=message;home();ui.removeCallbacks(recurring);
        int current=epoch;
        io.submit(()->{
            try{op.execute(current);}
            catch(Exception e){post(current,()->failed(e));}
        });
    }
    void failed(Exception e){
        busy=false;retries++;
        if(e instanceof Channel.Refused){
            String code=e.getMessage();
            if(code.equals("scope") || code.equals("period")){
                if(!selection().optString("scope").isEmpty() && retries<=1){
                    notice("As permissões ou os meses disponíveis mudaram. Atualizando a consulta.");
                    syncView("","");return;
                }
            }
            stopped=!code.equals("busy");
            status=code.equals("revoked")?"Dispositivo revogado":code.equals("expired")?"Autorização expirada":
                    code.equals("noVPN")?"VPN indisponível · escolha Perto em Mais":
                    stopped?"Acesso recusado ou convite expirado":"Computador ocupado";
        }else if(e instanceof SSLException || e instanceof SecurityException || e instanceof java.security.GeneralSecurityException){
            status="Erro de segurança · confira o computador e a data";stopped=true;
        }else if(e instanceof Vault.StorageException){
            status="Falha ao salvar no celular · confira o espaço disponível";stopped=true;
        }else if(e instanceof IOException){
            status=getSystemService(ConnectivityManager.class).getActiveNetwork()==null?"Offline":"Computador indisponível";
        }else status="Erro de comunicação · verifique a versão";
        home();
        if(paired() && !stopped && retries<=4)ui.postDelayed(recurring,15000L<<retries);
    }
    void pair(String qr){
        scanner=null;
        runTask("Aguardando pareamento",session->{
            JSONObject cfg=Channel.invite(qr);
            try(Channel channel=Channel.open(cfg)){
                JSONObject challenge=channel.authenticate("pair",cfg,vault.key(true));
                progress(session,"Confira no PC   ·   "+challenge.getString("code"));
                JSONObject approved=channel.receive();
                cfg.remove("token");
                cfg.put("device",approved.getString("device")).put("files",approved.getBoolean("files"));
                if(session!=epoch)return;
                vault.put("route",cfg);
                post(session,()->{busy=false;route=cfg;status="Pareado";home();syncNow();});
            }
        });
    }
    JSONObject selection(){
        JSONObject view=data==null?null:data.optJSONObject("selection");
        return view==null?new JSONObject():view;
    }
    void syncNow(){
        JSONObject view=selection();
        syncView(view.optString("scope"),view.optString("period"));
    }
    void chooseView(String scope,String period){
        if(!active || busy || !paired())return;
        count=12;stopped=false;retries=0;animating=true;
        syncView(scope,period);
    }
    void syncView(String scope,String period){
        if(!paired() || stopped || busy || scanner!=null)return;
        final JSONObject link=route, old=cache;
        runTask("Conectando…",session->{
            JSONObject cfg=new JSONObject(link.toString());
            JSONObject fresh;
            boolean remote;
            try(Channel channel=Channel.open(cfg)){
                remote=channel.remote;
                channel.authenticate("sync",cfg,vault.key(false));
                progress(session,remote?"Conexão remota · sincronizando":"Rede local · sincronizando");
                channel.send(new JSONObject().put("cursor",old.optString("cursor",""))
                        .put("catalog",true).put("scope",scope).put("period",period));
                fresh=Snapshot.apply(old,channel.receive());
                if(session!=epoch)return;
                JSONObject view=Snapshot.parse(fresh.getJSONObject("raw")).optJSONObject("selection");
                if(view!=null){
                    String vpn=view.getString("vpn");
                    if(!vpn.isEmpty() && !Channel.address(vpn))throw new SecurityException();
                    cfg.put("files",view.getBoolean("files")).put("vpn",vpn);
                    if(vpn.isEmpty() && "far".equals(cfg.optString("mode")))cfg.put("mode","auto");
                    vault.put("route",cfg);
                }else if(!scope.isEmpty())throw new SecurityException();
                vault.put("snapshot",fresh);
                post(session,()->{
                    try{route=cfg;cache=fresh;data=Snapshot.parse(fresh.getJSONObject("raw"));}
                    catch(Exception ignored){status="Não foi possível ler a cópia";}
                });
                channel.send(new JSONObject().put("ack",fresh.getString("cursor")));
                channel.receive();
            }
            if(session!=epoch)return;
            JSONObject parsed=Snapshot.parse(fresh.getJSONObject("raw"));
            files.reconcile(parsed.getJSONObject("receipts"));
            JSONObject q=vault.get("queue");
            boolean send=cfg.optBoolean("files") && hasPending(q);
            if(send){
                progress(session,"Enviando documentos…");
                for(int n=0;n<4 && session==epoch && files.sendOne(cfg);n++){}
            }
            JSONObject updated=vault.get("queue");
            post(session,()->{
                queue=updated;cache=fresh;data=parsed;busy=false;retries=0;
                status=remote?"Sincronizado · VPN privada":"Sincronizado · rede local";
                Reminder.schedule(this,hasPending(queue));
                home();ui.postDelayed(recurring,cfg.optBoolean("files") && hasPending(queue)?30000:120000);
            });
        });
    }
    boolean hasPending(JSONObject q){
        for(Iterator<String> it=q.keys();it.hasNext();)
            if(q.optJSONObject(it.next()).optString("state").equals("pending"))return true;
        return false;
    }
    void pick(){
        Intent i=new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*");
        i.putExtra(Intent.EXTRA_MIME_TYPES,new String[]{"application/pdf","text/csv","text/comma-separated-values",
            "image/jpeg","image/png","application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"});
        startActivityForResult(i,11);
    }
    protected void onActivityResult(int code,int result,Intent i){
        super.onActivityResult(code,result,i);
        if(code==11 && result==RESULT_OK && i!=null){
            selected=i.getData();
            if(vault.open() && active)enqueue();
        }
    }
    void enqueue(){
        if(busy || !paired() || !route.optBoolean("files"))return;
        Uri doc=selected;selected=null;
        String scope=selection().optString("scope");
        JSONObject business=data.optJSONObject("company");
        String name=business==null?"":business.optString("name");
        runTask("Protegendo arquivo…",session->{
            try{
                files.add(getContentResolver(),doc,scope,name);
                JSONObject q=vault.get("queue");
                post(session,()->{queue=q;busy=false;status="Na fila · aguardando envio";home();Reminder.schedule(this,true);stopped=false;syncNow();});
            }catch(Exception e){
                post(session,()->{busy=false;status="Arquivo não adicionado";home();
                    notice("Confira o nome, tipo, tamanho e se já existe uma cópia na fila.");});
            }
        });
    }
    void change(String id,String value){
        if(busy)return;
        try{files.change(id,value);queue=vault.get("queue");home();Reminder.schedule(this,hasPending(queue));
            if(value.equals("pending"))syncNow();}
        catch(Exception e){notice("Não foi possível atualizar o envio.");}
    }

    int dp(int n){return Math.round(n*getResources().getDisplayMetrics().density);}
    TextView text(String value,int size,int color){
        TextView t=new TextView(this);t.setText(value);t.setTextSize(size);t.setTextColor(color);
        t.setLineSpacing(dp(2),1);t.setPadding(0,dp(5),0,dp(5));return t;
    }
    Button btn(String label,Runnable call){
        Button b=new Button(this);b.setAllCaps(false);b.setText(label);b.setTextSize(15);
        b.setMinHeight(dp(48));b.setMinimumWidth(0);b.setMinWidth(0);b.setTextColor(GREEN);
        b.setBackgroundResource(android.R.drawable.list_selector_background);
        b.setPadding(dp(6),dp(6),dp(6),dp(6));b.setOnClickListener(v->call.run());return b;
    }
    void action(String label,Runnable call){
        Button b=btn(label,call);b.setEnabled(!busy);b.setAlpha(busy?.55f:1);
        b.setGravity(Gravity.START|Gravity.CENTER_VERTICAL);b.setTypeface(Typeface.DEFAULT_BOLD);
        body.addView(b,-1,-2);
    }
    void note(String s){body.addView(text(s,15,MUTED));}
    void title(String s){
        TextView t=text(s,27,GREEN);t.setTypeface(Typeface.SERIF);
        t.setPadding(0,dp(18),0,dp(8));body.addView(t);
    }
    void section(String s){
        TextView t=text(s,17,INK);t.setTypeface(Typeface.DEFAULT_BOLD);
        t.setPadding(0,dp(20),0,dp(6));body.addView(t);
    }
    void line(){
        View v=new View(this);v.setBackgroundColor(0xffd8ded5);body.addView(v,-1,dp(1));
    }
    void row(String name,String value){
        LinearLayout r=new LinearLayout(this);
        r.setGravity(Gravity.CENTER_VERTICAL);
        TextView t=text(value,16,GREEN);t.setGravity(Gravity.END);t.setTypeface(Typeface.DEFAULT_BOLD);
        r.addView(text(name,15,INK),new LinearLayout.LayoutParams(0,-2,1));
        r.addView(t,new LinearLayout.LayoutParams(0,-2,1));body.addView(r);line();
    }
    String money(JSONObject obj,String key) throws Exception{
        if(obj.isNull(key))return "Não informado";
        if(hidden)return "••••";
        return NumberFormat.getCurrencyInstance(pt).format(BigDecimal.valueOf(obj.getLong(key),2));
    }
    String date(String iso){return LocalDate.parse(iso).format(java.time.format.DateTimeFormatter.ofPattern("dd/MM/yyyy"));}
    void frame(boolean tabs){
        LinearLayout root=new LinearLayout(this);root.setOrientation(LinearLayout.VERTICAL);root.setBackgroundColor(PAPER);
        root.setOnApplyWindowInsetsListener((v,i)->{
            android.graphics.Insets bars=i.getInsets(WindowInsets.Type.systemBars()|WindowInsets.Type.displayCutout());
            v.setPadding(bars.left,bars.top,bars.right,bars.bottom);return i;});
        LinearLayout top=new LinearLayout(this);top.setBackgroundColor(GREEN);top.setGravity(Gravity.CENTER_VERTICAL);
        top.setPadding(dp(20),dp(5),dp(12),dp(5));
        TextView brand=text("JH   /   Bridge",19,PAPER);brand.setTypeface(Typeface.DEFAULT_BOLD);
        top.addView(brand,new LinearLayout.LayoutParams(0,-2,1));
        if(tabs){
            Button sync=btn("Atualizar",()->{retries=0;stopped=false;syncNow();});
            sync.setTextColor(PAPER);sync.setEnabled(!busy);top.addView(sync);
        }
        root.addView(top,-1,-2);
        if(busy){ProgressBar p=new ProgressBar(this,null,android.R.attr.progressBarStyleHorizontal);
            p.setIndeterminate(true);root.addView(p,-1,dp(4));}
        scroll=new ScrollView(this);scroll.setFillViewport(true);
        body=new LinearLayout(this);body.setOrientation(LinearLayout.VERTICAL);
        int pad=Math.max(dp(21),(getResources().getDisplayMetrics().widthPixels-dp(660))/2);
        body.setPadding(pad,dp(12),pad,dp(32));scroll.addView(body,-1,-2);
        root.addView(scroll,new LinearLayout.LayoutParams(-1,0,1));
        if(tabs){
            HorizontalScrollView bar=new HorizontalScrollView(this);bar.setFillViewport(true);
            LinearLayout nav=new LinearLayout(this);nav.setPadding(dp(6),0,dp(6),dp(3));
            for(int i=0;i<pages.length;i++){
                final int k=i;
                Button b=btn(pages[i],()->{if(tab!=k){tab=k;animating=true;home();}});
                b.setTextSize(14);b.setSelected(i==tab);
                if(i==tab){b.setTypeface(Typeface.DEFAULT_BOLD);b.setTextColor(PAPER);b.setBackgroundColor(GREEN);
                    b.post(()->bar.scrollTo(Math.max(0,b.getLeft()-dp(100)),0));}
                nav.addView(b,new LinearLayout.LayoutParams(-2,-2,1));
            }
            bar.addView(nav);root.addView(bar,-1,-2);
        }
        setContentView(root);
    }
    void home(){
        if(!active || !vault.open())return;
        int y=scroll==null || animating?0:scroll.getScrollY();
        frame(paired());
        if(!paired()){
            title("Conectar ao computador");
            note("1    No PC, clique em Conectar celular.");
            note("2    Na mesma rede, leia o QR da tela.");
            note("3    Compare os códigos antes de autorizar no computador.");
            section(status);
            if(!busy)action("Ler QR do computador",this::scan);
            return;
        }
        try{
            TextView state=text(status,15,GREEN);state.setTypeface(Typeface.DEFAULT_BOLD);body.addView(state);
            if(cache.has("updated")){
                long time=cache.getLong("updated");
                String label=new SimpleDateFormat("dd/MM/yyyy 'às' HH:mm",pt).format(new Date(time));
                note("Última sincronização em "+label);
                if(!status.startsWith("Sincronizado") || System.currentTimeMillis()-time>600000)
                    note("Cópia local • Os dados podem estar desatualizados.");
            }else note("Primeira sincronização pendente. Ainda não há dados para consulta.");
            if(hasPending(queue))note("Há documentos na fila deste celular.");
            line();
            if(tab==3)documents();
            else if(tab==4)more();
            else if(data.has("company")){
                JSONObject company=data.getJSONObject("company");
                selectors(company);
                if(tab==0)overview(company);
                if(tab==1)finances();
                if(tab==2)analysis();
            }
            if(animating && ValueAnimator.areAnimatorsEnabled()){
                body.setAlpha(.5f);body.setTranslationY(dp(6));
                body.animate().alpha(1).translationY(0).setDuration(155).start();
            }
            animating=false;
            scroll.post(()->scroll.scrollTo(0,y));
        }catch(Exception e){note("Não foi possível exibir esta seção. Atualize a cópia pelo computador.");}
    }
    void selectors(JSONObject company)throws Exception{
        JSONObject view=selection();
        if(!view.has("choices")){
            title(company.getString("name"));note(company.getString("period"));
            note("Atualize o Bridge no PC para trocar de negócio e período.");
        }else{
            JSONArray options=view.getJSONArray("choices"),dates=view.getJSONArray("periods");
            String scope=view.getString("scope");
            String[] names=new String[options.length()],ids=new String[options.length()];
            for(int i=0;i<names.length;i++){
                JSONObject item=options.getJSONObject(i);
                names[i]=item.getString("name");ids[i]=item.getString("id");
            }
            String[] labels=new String[dates.length()+1],keys=new String[dates.length()+1];
            labels[0]="Último mês com registros";keys[0]="";
            for(int i=1;i<labels.length;i++){
                keys[i]=dates.getString(i-1);
                labels[i]=YearMonth.parse(keys[i]).format(java.time.format.DateTimeFormatter.ofPattern("MMMM 'de' yyyy",pt));
            }
            Button business=btn(company.getString("name")+"  ▾",()->{
                if(names.length<2){permissionsHelp();return;}
                new AlertDialog.Builder(this).setTitle("Escolher negócio")
                    .setSingleChoiceItems(names,Arrays.asList(ids).indexOf(scope),(d,n)->{
                        d.dismiss();if(!scope.equals(ids[n]))chooseView(ids[n],"");
                    }).setNegativeButton("Voltar",null).show();
            });
            business.setGravity(Gravity.START|Gravity.CENTER_VERTICAL);business.setTypeface(Typeface.SERIF);
            business.setTextSize(25);business.setEnabled(!busy);
            business.setContentDescription("Trocar negócio. Atual, "+company.getString("name"));
            body.addView(business,-1,-2);
            String period=view.optString("period");
            Button month=btn(company.getString("period")+(period.isEmpty()?"  ·  último":"")+"  ▾",()->{
                if(dates.length()==0){permissionsHelp();return;}
                new AlertDialog.Builder(this).setTitle("Período da análise")
                    .setSingleChoiceItems(labels,Arrays.asList(keys).indexOf(period),(d,n)->{
                        d.dismiss();if(!keys[n].equals(period))chooseView(scope,keys[n]);
                    }).setNegativeButton("Voltar",null).show();
            });
            month.setGravity(Gravity.START|Gravity.CENTER_VERTICAL);month.setEnabled(!busy);
            month.setBackgroundColor(0xffe6ede3);
            month.setPadding(dp(12),dp(6),dp(8),dp(6));body.addView(month,-1,-2);
        }
        if(company.optBoolean("partial") || company.optBoolean("demo"))
            note((company.optBoolean("partial")?"Período em curso   ":"")+(company.optBoolean("demo")?"Dados fictícios":""));
    }
    void permissionsHelp(){
        new AlertDialog.Builder(this).setTitle("Permissões do aparelho")
            .setMessage("No PC, abra Conectar celular › Celulares. Selecione seu aparelho e toque em Permissões para liberar outros negócios, meses ou envios.")
            .setPositiveButton("Atualizar", (d,w)->{stopped=false;syncNow();}).setNegativeButton("Fechar",null).show();
    }
    void connectionMode(){
        String[] modes={"auto","near","far"};
        String[] names={"Automático  ·  perto, depois VPN","Perto  ·  mesma rede","Longe  ·  VPN privada"};
        new AlertDialog.Builder(this).setTitle("Como conectar?")
            .setSingleChoiceItems(names,Arrays.asList(modes).indexOf(route.optString("mode","auto")),(d,n)->{
                d.dismiss();
                if(!active || !paired() || busy)return;
                if(n==2 && !Channel.address(route.optString("vpn"))){
                    notice("Selecione a VPN no PC e atualize o celular na rede local primeiro.");return;
                }
                try{
                    JSONObject next=new JSONObject(route.toString()).put("mode",modes[n]);
                    vault.put("route",next);route=next;stopped=false;retries=0;syncNow();
                }catch(Exception e){notice("Não foi possível salvar o modo de conexão.");}
            }).setNegativeButton("Voltar",null).show();
    }
    void overview(JSONObject company)throws Exception{
        JSONObject f=data.getJSONObject("finance"),cash=data.getJSONObject("cash");
        section("Resultado operacional estimado");
        TextView big=text(f.optBoolean("has_data")?money(f,"resultado_cents"):"Sem registros",32,GREEN);
        big.setTypeface(Typeface.DEFAULT_BOLD);body.addView(big);
        row("Faturamento",money(f,"faturamento_cents"));
        row("Gastos",money(f,"despesas_total_cents"));
        section("Fluxo de caixa");
        row("Recebimentos",money(cash,"inflows_cents"));
        row("Pagamentos",money(cash,"outflows_cents"));
        row("Variação",money(cash,"net_cents"));
        row("Saldo final",money(cash,"closing_balance_cents"));
        if(!cash.optBoolean("opening_known"))note("Sem saldo inicial, não é possível determinar o saldo final.");
        section("Para acompanhar");
        row("Revisões de alto impacto",company.getString("reviews"));
        row("Metas",String.valueOf(data.getJSONArray("goals").length()));
        if(!hidden && data.getJSONArray("tips").length()>0)note(data.getJSONArray("tips").getJSONObject(0).getString("objective"));
        action("Ver análise e metas",()->{tab=2;animating=true;home();});
    }
    void finances()throws Exception{
        section("Receita e despesas");
        JSONObject f=data.getJSONObject("finance");
        row("Receita total",money(f,"receitas_total_cents"));
        row("Custos variáveis",money(f,"custos_variaveis_cents"));
        row("Despesas fixas",money(f,"despesas_fixas_cents"));
        row("Ponto de equilíbrio",money(f,"ponto_equilibrio_cents"));
        section("Histórico mensal");
        JSONArray h=data.getJSONArray("history");
        long peak=1;
        for(int i=0;i<h.length();i++)peak=Math.max(peak,h.getJSONObject(i).optLong("revenue_cents",0));
        for(int i=0;i<h.length();i++){
            JSONObject m=h.getJSONObject(i);
            row(m.getString("label")+" · vendas",m.getBoolean("has_data")?money(m,"revenue_cents"):"Sem registros");
            if(!hidden && m.getBoolean("has_data")){
                ProgressBar bar=new ProgressBar(this,null,android.R.attr.progressBarStyleHorizontal);
                bar.setProgressTintList(android.content.res.ColorStateList.valueOf(GREEN));
                bar.setProgress((int)(100d*m.optLong("revenue_cents",0)/peak));
                bar.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);body.addView(bar,-1,dp(9));
                row("Resultado",money(m,"result_cents"));
            }
        }
        if(!data.has("order")){note("O computador compartilhou apenas o resumo.");return;}
        section("Gastos por categoria");
        JSONArray cats=data.getJSONArray("categories");
        for(int i=0;i<cats.length();i++)row(cats.getJSONObject(i).getString("name"),money(cats.getJSONObject(i),"value_cents"));
        section("Movimentos recentes");
        JSONArray entries=data.getJSONArray("order");
        for(int i=0;i<Math.min(count,entries.length());i++){
            JSONObject e=data.getJSONObject("e"+entries.getString(i));
            row(date(e.getString("date"))+" · "+e.getString("type")+"\n"+e.optString("category")+" · "+e.getString("status"),money(e,"cents"));
        }
        if(count<entries.length())action("Mostrar mais movimentos",()->{count+=12;home();});
    }
    void analysis()throws Exception{
        if(hidden){note("Reative os valores em Mais para consultar relatórios.");return;}
        section("Relatório do período");
        JSONObject report=data.getJSONObject("report");
        for(String k:new String[]{"situacao_geral","mudancas_relevantes","pontos_positivos"}){
            JSONArray lines=report.optJSONArray(k);
            if(lines!=null)for(int i=0;i<lines.length();i++)note(lines.getString(i));
        }
        for(String k:new String[]{"alerts","tips","goals"}){
            section(k.equals("tips")?"Recomendações":k.equals("alerts")?"Diagnóstico":"Metas");
            JSONArray a=data.getJSONArray(k);
            if(a.length()==0)note("Nenhum item neste resumo.");
            for(int i=0;i<a.length();i++){
                JSONObject o=a.getJSONObject(i);
                if(k.equals("goals")){
                    row(o.getString("title"),money(o,"target_cents"));
                    note("Até "+date(o.getString("end_date"))+" · Atual "+money(o,"current_cents"));
                }else{
                    body.addView(text(o.optString("title",o.optString("name")),16,GREEN));
                    note(o.optString("explanation",o.optString("objective")));line();
                }
            }
        }
    }
    String label(String state){
        switch(state){
            case "received":return "Recebido · aguardando processamento";
            case "saved":return "Processado · cópia salva no PC";
            case "rejected":return "Recusado no computador";
            case "cancelled":return "Cancelado";
            case "failed":return "Falha na validação";
            default:return "Pendente · aguardando conexão";
        }
    }
    void documents()throws Exception{
        title("Documentos");
        if(data.has("company"))note("Destino  ·  "+data.getJSONObject("company").getString("name")+"   ·   Troque em Início");
        boolean allowed=route.optBoolean("files");
        if(!allowed){
            note("O envio está desativado neste aparelho.");
            action("Como liberar no PC",this::permissionsHelp);
        }else{
            note("PDF, CSV, XLSX, JPG ou PNG. Até 4 MiB por arquivo, 16 megapixels por foto e 20 MiB na fila.");
            action("Escolher arquivo ou foto",this::pick);
            if(hasPending(queue))action("Enviar agora",()->{stopped=false;syncNow();});
        }
        for(Iterator<String> it=queue.keys();it.hasNext();){
            String id=it.next();JSONObject item=queue.getJSONObject(id);String state=item.getString("state");
            section(item.getString("name"));
            note((item.getInt("size")+1023)/1024+" KiB  ·  "+label(state));
            if(!item.optString("company").isEmpty())note(item.optString("company"));
            if(state.equals("failed")){
                switch(item.optString("reason")){
                    case "scope":note("O negócio de destino não está liberado. Verifique as permissões no PC.");break;
                    case "filename":note("Renomeie o arquivo no celular e selecione-o novamente.");break;
                    case "full":note("Caixa do PC cheia. Revise os documentos recebidos.");break;
                    case "validationTimeout":note("O PC precisou de mais tempo. Tente com o Bridge aberto.");break;
                    case "invalidFile":note("Confira o formato. Use uma foto de até 16 MP ou documento sem senha, fórmulas ou conteúdo ativo.");break;
                    default:note("Confira a permissão de envio e o formato do arquivo.");
                }
                if(allowed)action("Tentar novamente",()->change(id,"pending"));
            }
            if(state.equals("pending")||state.equals("failed"))action("Cancelar envio",()->change(id,"cancelled"));
            line();
        }
    }
    void more()throws Exception{
        title("Conexão e privacidade");
        String mode=route.optString("mode","auto");
        action("Conexão  ·  "+(mode.equals("near")?"Perto":mode.equals("far")?"Longe":"Automática")+"  ▾",this::connectionMode);
        note("Perto usa a rede do computador. Longe usa uma VPN privada já configurada nos dois aparelhos.");
        note("Vínculo Android  ·  "+route.getString("device").substring(0,8));
        note("Rede local  ·  "+route.getString("lan"));
        note(route.optString("vpn").isEmpty()?"VPN não configurada":"Rede privada  ·  "+route.getString("vpn"));
        if(cache.has("stamp"))note("Dados do PC em "+OffsetDateTime.parse(cache.getString("stamp")).atZoneSameInstant(
            ZoneId.systemDefault()).format(java.time.format.DateTimeFormatter.ofPattern("dd/MM/yyyy HH:mm")));
        action("Atualizar endereço local",this::changeAddress);
        action(hidden?"Mostrar valores":"Ocultar valores",()->{hidden=!hidden;home();});
        if(Build.VERSION.SDK_INT>=33)action("Permitir lembretes da fila",()->requestPermissions(
            new String[]{Manifest.permission.POST_NOTIFICATIONS},22));
        note("O painel atualiza enquanto está aberto. Ao sair, os dados ficam bloqueados. Para interromper o acesso, revogue este celular no PC.");
        action("Desvincular e apagar dados",this::forget);
    }
    void changeAddress(){
        EditText ip=new EditText(this);
        ip.setSingleLine();ip.setText(route.optString("lan"));ip.setHint("IPv4 privado do computador");
        new AlertDialog.Builder(this).setTitle("Endereço mostrado no PC").setView(ip).setNegativeButton("Voltar",null)
            .setPositiveButton("Salvar",(d,w)->{
                try{
                    if(!Channel.address(ip.getText().toString()))throw new IOException();
                    route.put("lan",ip.getText().toString());vault.put("route",route);stopped=false;syncNow();
                }catch(Exception e){notice("Confira o IPv4 da rede privada.");}
            }).show();
    }
}
