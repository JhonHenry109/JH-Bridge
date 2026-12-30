package br.com.jh.bridge;

import android.hardware.Camera;
import android.view.*;
import android.widget.*;
import com.google.zxing.*;
import com.google.zxing.common.HybridBinarizer;
import com.google.zxing.qrcode.QRCodeReader;

/** Prévia efêmera. Somente a luminância é usada, nenhuma foto é gravada. */
@SuppressWarnings("deprecation")
final class Scanner implements SurfaceHolder.Callback {
    final Main host;
    Camera camera;
    long last;
    Scanner(Main host) {
        this.host=host;
        FrameLayout frame=new FrameLayout(host);
        SurfaceView surface=new SurfaceView(host);
        frame.addView(surface);
        surface.getHolder().addCallback(this);
        TextView hint=host.text("Centralize o QR do Bridge  •  Toque para voltar",16,Main.PAPER);
        hint.setBackgroundColor(Main.GREEN);
        hint.setPadding(32,60,32,60);
        hint.setOnClickListener(v->{stop();host.home();});
        frame.addView(hint,new FrameLayout.LayoutParams(-1,-2,Gravity.BOTTOM));
        host.setContentView(frame);
    }
    void stop(){
        if(camera!=null){
            camera.setPreviewCallback(null);
            camera.stopPreview();
            camera.release();
            camera=null;
        }
    }
    public void surfaceDestroyed(SurfaceHolder h){stop();}
    public void surfaceChanged(SurfaceHolder h,int f,int w,int height){}
    public void surfaceCreated(SurfaceHolder holder){
        try {
            camera=Camera.open();
            Camera.Parameters p=camera.getParameters();
            if(p.getSupportedFocusModes().contains("continuous-picture"))p.setFocusMode("continuous-picture");
            Camera.Size best=null;
            for(Camera.Size s:p.getSupportedPreviewSizes())
                if(s.width<=1280 && (best==null || s.width>best.width)) best=s;
            if(best!=null)p.setPreviewSize(best.width,best.height);
            camera.setParameters(p);
            camera.setDisplayOrientation((450-90*host.getDisplay().getRotation())%360);
            camera.setPreviewDisplay(holder);
            camera.setPreviewCallback((data,c)->{
                long now=android.os.SystemClock.elapsedRealtime();
                if(camera==null || now-last<300)return;
                last=now;
                Camera.Size dim=c.getParameters().getPreviewSize();
                try{
                    PlanarYUVLuminanceSource luma=new PlanarYUVLuminanceSource(data,dim.width,dim.height,0,0,
                            dim.width,dim.height,false);
                    Result result=new QRCodeReader().decode(new BinaryBitmap(new HybridBinarizer(luma)));
                    String qr=result.getText();
                    Channel.invite(qr);
                    stop();
                    host.pair(qr);
                }catch(Exception ignored){}
            });
            camera.startPreview();
        }catch(Exception e){stop();host.notice("Câmera indisponível. Confira a permissão e tente novamente.");host.home();}
    }
}
