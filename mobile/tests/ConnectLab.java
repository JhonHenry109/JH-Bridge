package br.com.jh.bridge;

import android.app.Instrumentation;
import android.content.*;
import android.database.Cursor;
import android.database.MatrixCursor;
import android.graphics.*;
import android.net.Uri;
import android.os.*;
import android.provider.OpenableColumns;
import android.view.View;
import com.google.zxing.BinaryBitmap;
import com.google.zxing.RGBLuminanceSource;
import com.google.zxing.common.HybridBinarizer;
import com.google.zxing.qrcode.QRCodeReader;
import java.io.*;
import java.nio.file.Files;
import java.nio.file.StandardCopyOption;
import java.util.concurrent.atomic.AtomicReference;
import java.util.function.BooleanSupplier;

import static java.nio.charset.StandardCharsets.UTF_8;

/** APK de instrumentação isolado. Nenhuma credencial é recebida ou registrada aqui. */
public final class ConnectLab extends Instrumentation {
    private static final String PACKAGE="br.com.jh.bridge.lab31";
    private static final Uri CSV=Uri.parse("content://br.com.jh.bridge.lab31.sample/arquivo");
    private File dir;
    private Main main;
    private String run;

    /** Provedor privado que só oferece um único arquivo sintético em modo de leitura. */
    public static final class Sample extends ContentProvider {
        public boolean onCreate(){return true;}
        public String getType(Uri uri){return "text/csv";}
        public Cursor query(Uri uri,String[] cols,String where,String[] args,String order){
            if(!CSV.equals(uri))throw new IllegalArgumentException();
            MatrixCursor out=new MatrixCursor(new String[]{OpenableColumns.DISPLAY_NAME});
            out.addRow(new String[]{"Ensaio.csv"});
            return out;
        }
        public ParcelFileDescriptor openFile(Uri uri,String mode)throws FileNotFoundException{
            if(!CSV.equals(uri)||!"r".equals(mode))throw new FileNotFoundException();
            return ParcelFileDescriptor.open(new File(getContext().getCacheDir(),"sample.csv"),
                    ParcelFileDescriptor.MODE_READ_ONLY);
        }
        public Uri insert(Uri u,ContentValues v){throw new UnsupportedOperationException();}
        public int delete(Uri u,String w,String[] a){throw new UnsupportedOperationException();}
        public int update(Uri u,ContentValues v,String w,String[] a){throw new UnsupportedOperationException();}
    }

    @Override public void onCreate(Bundle args){
        super.onCreate(args);
        run=args.getString("run","");
        start();
    }
    private File file(String name){return new File(dir,run+"."+name);}
    private void stage(String state)throws IOException{
        Files.write(file("tmp").toPath(),state.getBytes(UTF_8));
        Files.move(file("tmp").toPath(),file("state").toPath(),
                StandardCopyOption.ATOMIC_MOVE,StandardCopyOption.REPLACE_EXISTING);
    }
    private void signal(String name)throws Exception{
        stage(name);
        await(()->file(name).isFile(),180);
    }
    private void await(BooleanSupplier ok,int seconds)throws Exception{
        long stop=SystemClock.elapsedRealtime()+seconds*1000L;
        while(SystemClock.elapsedRealtime()<stop){
            // Barreira com o loop da interface. Um vínculo pode ser lido antes do restante do cofre.
            boolean[] ready={false};
            runOnMainSync(()->ready[0]=ok.getAsBoolean());
            if(ready[0])return;
            SystemClock.sleep(400);
        }
        throw new IOException("tempo");
    }
    private void show(int tab,String name)throws Exception{
        if(!main.data.getJSONObject("company").getBoolean("demo"))throw new SecurityException();
        runOnMainSync(()->{main.tab=tab;main.animating=true;main.home();});
        waitForIdleSync();
        SystemClock.sleep(800);
        AtomicReference<Bitmap> frame=new AtomicReference<>();
        runOnMainSync(()->{
            View v=main.getWindow().getDecorView();
            Bitmap b=Bitmap.createBitmap(v.getWidth(),v.getHeight(),Bitmap.Config.ARGB_8888);
            v.draw(new Canvas(b));
            frame.set(b);
        });
        Bitmap b=frame.get();
        try(FileOutputStream out=new FileOutputStream(file(name+".png"))){
            if(!b.compress(Bitmap.CompressFormat.PNG,100,out))throw new IOException();
        }finally{b.recycle();}
    }
    private void pair()throws Exception{
        signal("qr");
        File png=file("qr");
        Bitmap b=BitmapFactory.decodeFile(png.getPath());
        if(!png.delete()||b==null)throw new IOException();
        int w=b.getWidth(),h=b.getHeight();
        int[] pixels=new int[w*h];
        b.getPixels(pixels,0,w,0,0,w,h);
        b.recycle();
        BinaryBitmap scan=new BinaryBitmap(new HybridBinarizer(new RGBLuminanceSource(w,h,pixels)));
        String qr=new QRCodeReader().decode(scan).getText();
        org.json.JSONObject route=Channel.invite(qr);
        if(!"10.0.2.2".equals(route.getString("lan"))||!route.getString("vpn").isEmpty())throw new SecurityException();
        runOnMainSync(()->main.pair(qr));
        await(()->main.status.startsWith("Confira no PC")||!main.busy,100);
        if(!main.status.startsWith("Confira no PC"))throw new IOException("sem código");
        stage("confirm "+main.status.substring(main.status.length()-6));
        await(()->!main.busy,180);
        if(!main.paired())throw new SecurityException();
    }
    private void refresh(String action,BooleanSupplier valid)throws Exception{
        for(int attempt=0;attempt<3;attempt++){
            stage(action+attempt);
            runOnMainSync(()->main.syncNow());
            await(()->!main.busy,120);
            if(valid.getAsBoolean())return;
            if(main.stopped)break;
            SystemClock.sleep(1500);
        }
        throw new IOException("sem confirmação");
    }
    private boolean amount(long expected){
        return main.status.startsWith("Sincronizado") && main.data!=null && main.data.has("finance")
                && main.data.optJSONObject("finance").optLong("resultado_cents")==expected;
    }
    @Override public void onStart(){
        boolean success=false;
        try{
            Context c=getTargetContext();
            if(!PACKAGE.equals(c.getPackageName())||!run.matches("[0-9a-f]{16}")
                    ||!(Build.FINGERPRINT.contains("generic")||Build.FINGERPRINT.contains("sdk")))return;
            dir=c.getFilesDir();
            stage("starting");
            main=(Main)startActivitySync(new Intent(c,Main.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
            stage("auth");
            await(()->main.vault!=null&&main.vault.open()&&main.route!=null&&main.data!=null,300);
            if(main.paired())throw new IllegalStateException("use um ambiente sem vínculo");
            pair();
            if(!amount(40000))refresh("initial",()->amount(40000));
            show(0,"before");
            signal("update");
            refresh("change",()->amount(40001));
            show(0,"after");
            stage("period");
            String home=main.selection().getString("scope");
            runOnMainSync(()->main.chooseView(home,"2026-10"));
            await(()->!main.busy,120);
            if(!amount(30000))throw new IOException("período");
            org.json.JSONArray businesses=main.selection().getJSONArray("choices");
            if(businesses.length()!=2)throw new SecurityException();
            String other=businesses.getJSONObject(0).getString("id");
            if(home.equals(other))other=businesses.getJSONObject(1).getString("id");
            final String next=other;
            stage("company");
            runOnMainSync(()->main.chooseView(next,""));
            await(()->!main.busy,120);
            if(!"Loja de ensaio".equals(main.data.getJSONObject("company").getString("name")))
                throw new IOException("negócio");
            runOnMainSync(()->main.chooseView(home,""));
            await(()->!main.busy,120);
            if(!amount(40001))throw new IOException("retorno");
            signal("disconnect");
            Files.write(new File(c.getCacheDir(),"sample.csv").toPath(),"data;valor\n2026-11-01;10\n".getBytes(UTF_8));
            runOnMainSync(()->{main.tab=3;main.selected=CSV;main.enqueue();});
            await(()->!main.busy,60);
            if(!main.hasPending(main.queue)||main.queue.length()!=1)throw new IOException("fila");
            show(3,"pending");
            signal("reconnect");
            refresh("send",()->amount(40001)&&!main.hasPending(main.queue));
            String id=main.queue.keys().next();
            if(!"received".equals(main.queue.getJSONObject(id).getString("state"))
                    || main.vault.file(id).getBaseFile().exists())throw new IOException("recibo");
            show(3,"receipt");
            signal("revoke");
            refresh("check",()->main.stopped&&"Dispositivo revogado".equals(main.status));
            show(0,"revoked");
            stage("done");
            success=true;
        }catch(Throwable e){
            if(dir!=null)try{stage("failed "+e.getClass().getSimpleName());}catch(IOException ignored){}
        }finally{finish(success?-1:0,new Bundle());}
    }
}
