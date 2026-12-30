package br.com.jh.bridge;

import java.awt.image.BufferedImage;
import javax.imageio.ImageIO;
import javax.net.ssl.SSLException;
import java.io.*;
import java.net.*;
import java.security.*;
import java.util.*;
import org.json.*;
import com.google.zxing.*;
import com.google.zxing.qrcode.QRCodeReader;
import com.google.zxing.common.HybridBinarizer;

public final class Interop {
    static final BufferedReader input=new BufferedReader(new InputStreamReader(System.in));
    static InetSocketAddress endpoint;
    static Channel open(JSONObject route)throws Exception{return new Channel(route,false,endpoint);}
    public static void main(String[] argv)throws Exception{
        endpoint=new InetSocketAddress("127.0.0.1",Integer.parseInt(argv[0]));
        BufferedImage img=ImageIO.read(new ByteArrayInputStream(Base64.getDecoder().decode(input.readLine())));
        int w=img.getWidth(),h=img.getHeight();
        Result qr=new QRCodeReader().decode(new BinaryBitmap(new HybridBinarizer(
                    new RGBLuminanceSource(w,h,img.getRGB(0,0,w,h,null,0,w)))));
        JSONObject route=Channel.invite(qr.getText());
        try(Channel wrong=open(new JSONObject(route.toString()).put("pin","0".repeat(64)))){
            throw new AssertionError("pin");
        }catch(SSLException expected){}
        KeyPairGenerator gen=KeyPairGenerator.getInstance("EC");
        gen.initialize(256);
        KeyPair key=gen.generateKeyPair();
        try(Channel c=open(route)){
            System.out.println(c.authenticate("pair",route,key).getString("code"));
            route.remove("token");
            route.put("device",c.receive().getString("device"));
        }
        JSONObject cache=new JSONObject();
        for(int i=0;i<3;i++){
            try(Channel c=open(route)){
                c.authenticate("sync",route,key);
                c.send(new JSONObject().put("cursor",cache.optString("cursor")));
                JSONObject delta=c.receive();
                JSONObject bad=new JSONObject(delta.toString()).put("cursor","broken");
                try{Snapshot.apply(cache,bad);throw new AssertionError("corruption");}
                catch(SecurityException expected){}
                cache=Snapshot.apply(cache,delta);
                JSONObject data=Snapshot.parse(cache.getJSONObject("raw"));
                if(data.getJSONObject("finance").getLong("resultado_cents")!=(i==0?40000:40001))
                    throw new AssertionError("finance");
                if(i==2 && delta.getJSONObject("put").length()!=0)throw new AssertionError("extra");
                c.send(new JSONObject().put("ack",cache.getString("cursor")));
                if(!c.receive().getBoolean("ok"))throw new AssertionError("ack");
                System.out.println("ok "+delta.getJSONObject("put").length());
                input.readLine();
            }
        }
        try(Channel c=open(route)){
            c.authenticate("sync",route,key);throw new AssertionError("revoked");
        }catch(Channel.Refused r){if(!r.getMessage().equals("revoked"))throw r;}
        System.out.println("OK");
    }
}
