package br.com.jh.bridge;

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
    static Channel open(JSONObject route)throws Exception{return endpoint==null ? Channel.open(route) : new Channel(route,false,endpoint);}
    public static void main(String[] argv)throws Exception{
        if(!"virtual".equals(argv[0])) endpoint=new InetSocketAddress("127.0.0.1",Integer.parseInt(argv[0]));
        System.out.println("ready");
        byte[] img=Base64.getDecoder().decode(input.readLine());
        int w=(int)Math.sqrt(img.length);
        Result qr=new QRCodeReader().decode(new BinaryBitmap(new HybridBinarizer(
                    new PlanarYUVLuminanceSource(img,w,w,0,0,w,w,false))));
        JSONObject route=Channel.invite(qr.getText());
        try(Channel wrong=open(new JSONObject(route.toString()).put("pin","0"))){
            throw new AssertionError("pin");
        }catch(SSLException expected){}
        KeyPairGenerator gen=KeyPairGenerator.getInstance("EC");
        gen.initialize(256);
        KeyPair key=gen.generateKeyPair();
        String local;
        try(Channel c=open(route)){
            local=c.socket.getLocalAddress().getHostAddress();
            System.out.println(c.authenticate("pair",route,key).getString("code"));
            route.remove("token");
            route.put("device",c.receive().getString("device"));
        }
        JSONObject cache=new JSONObject();
        for(int i=0;i<3;i++){
            JSONObject path=route;
            boolean fallback=endpoint==null && i==1;
            if(fallback){
                // O alvo primário é o próprio AVD, onde não existe servidor.
                // A segunda rota continua no loopback do PC. Não inicia VPN.
                if(local.startsWith("::ffff:"))local=local.substring(7);
                if(!Channel.address(local))throw new AssertionError("local");
                path=new JSONObject(route.toString()).put("lan",local).put("vpn",route.getString("lan"));
            }
            try(Channel c=open(path)){
                if(c.remote!=fallback)throw new AssertionError("route");
                c.authenticate("sync",route,key);
                c.send(new JSONObject().put("cursor",cache.optString("cursor")));
                JSONObject delta=c.receive();
                JSONObject previous=cache;
                cache=Snapshot.apply(previous,delta);
                c.send(new JSONObject().put("ack",cache.getString("cursor")));
                if(!c.receive().getBoolean("ok"))throw new AssertionError("ack");
                // O ensaio negativo é uma operação adicional fora do caminho do ACK.
                JSONObject bad=new JSONObject(delta.toString()).put("cursor","broken");
                try{Snapshot.apply(previous,bad);throw new AssertionError("corruption");}
                catch(SecurityException expected){}
                JSONObject data=Snapshot.parse(cache.getJSONObject("raw"));
                if(data.getJSONObject("finance").getLong("resultado_cents")!=(i==0?40000:40001))
                    throw new AssertionError("finance");
                if(i==2 && delta.getJSONObject("put").length()!=0)throw new AssertionError("extra");
                System.out.println("ok "+delta.getJSONObject("put").length());
                input.readLine();
            }
        }
        // Mesmo vínculo, outro mês e outro negócio, com o PC em uma empresa diferente.
        String home="",other="";
        for(int i=0;i<3;i++){
            try(Channel c=open(route)){
                c.authenticate("sync",route,key);
                c.send(new JSONObject().put("catalog",true).put("cursor",cache.getString("cursor"))
                        .put("scope",i==1?other:home).put("period",i==0?"2026-10":""));
                cache=Snapshot.apply(cache,c.receive());
                c.send(new JSONObject().put("ack",cache.getString("cursor")));
                if(!c.receive().getBoolean("ok"))throw new AssertionError("ack");
                JSONObject data=Snapshot.parse(cache.getJSONObject("raw"));
                JSONObject selection=data.getJSONObject("selection");
                if(i==0){
                    home=selection.getString("scope");
                    JSONArray options=selection.getJSONArray("choices");
                    if(options.length()!=2||!selection.getBoolean("files"))throw new AssertionError("rights");
                    for(int j=0;j<options.length();j++){
                        String id=options.getJSONObject(j).getString("id");
                        if(!id.equals(home))other=id;
                    }
                    if(other.isEmpty()||data.getJSONObject("finance").getLong("resultado_cents")!=30000)
                        throw new AssertionError("period");
                }else if(i==1){
                    if(!selection.getString("scope").equals(other)
                            ||!"Loja de ensaio".equals(data.getJSONObject("company").getString("name"))
                            ||data.getJSONArray("order").length()!=0)
                        throw new AssertionError("scope");
                }else if(!selection.getString("scope").equals(home)
                        ||data.getJSONObject("finance").getLong("resultado_cents")!=40001){
                    throw new AssertionError("return");
                }
            }
        }
        System.out.println("selection");
        byte[] csv="data;valor\n2026-11-01;10\n".getBytes(java.nio.charset.StandardCharsets.UTF_8);
        String id=UUID.randomUUID().toString().replace("-","");
        for(int i=0;i<2;i++){
            try(Channel c=open(route)){
                c.authenticate("upload",route,key);
                c.send(new JSONObject().put("name","Ensaio.csv").put("sha",Channel.sha(csv))
                        .put("id",id).put("scope",home).put("content",Base64.getEncoder().encodeToString(csv)));
                JSONObject ack=c.receive();
                if(!id.equals(ack.getString("id")) || !"received".equals(ack.getString("status")))
                    throw new AssertionError("receipt");
            }
        }
        System.out.println("receipt");
        input.readLine();
        try(Channel c=open(route)){
            c.authenticate("sync",route,key);throw new AssertionError("revoked");
        }catch(Channel.Refused r){if(!r.getMessage().equals("revoked"))throw r;}
        System.out.println("OK");
    }
}
