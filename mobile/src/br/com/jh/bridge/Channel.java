package br.com.jh.bridge;

import org.json.*;
import javax.net.ssl.*;
import java.io.*;
import java.net.*;
import java.security.*;
import java.security.cert.CertificateException;
import java.security.cert.X509Certificate;
import java.util.*;
import static java.nio.charset.StandardCharsets.UTF_8;

/** Uma operação por conexão. Usado também pelo teste de interoperabilidade JVM. */
final class Channel implements AutoCloseable {
    static final class Refused extends IOException {
        Refused(String message) { super(message); }
    }
    static String sha(byte[] data) throws GeneralSecurityException {
        StringBuilder out = new StringBuilder();
        for (byte b : MessageDigest.getInstance("SHA-256").digest(data))
            out.append(Character.forDigit((b & 255) >>> 4, 16)).append(Character.forDigit(b & 15, 16));
        return out.toString();
    }
    static boolean address(String ip) {
        if (!ip.matches("([0-9]{1,3}\\.){3}[0-9]{1,3}")) return false;
        String[] parts = ip.split("\\.");
        for (String p : parts) if (Integer.parseInt(p)>255 || (p.length()>1 && p.startsWith("0"))) return false;
        int a=Integer.parseInt(parts[0]), b=Integer.parseInt(parts[1]);
        return a==10 || a==172 && b>=16 && b<=31 || a==192 && b==168 || a==100 && b>=64 && b<=127;
    }
    static JSONObject invite(String qr) throws Exception {
        if (qr.length()>600) throw new SecurityException();
        JSONObject j=new JSONObject(qr);
        if (j.getInt("v")!=1 || j.getInt("port")!=47653 || !address(j.getString("lan"))
                || (!j.getString("vpn").isEmpty() && !address(j.getString("vpn")))
                || !j.getString("pin").matches("[a-f0-9]{64}") || !j.getString("token").matches("[a-f0-9]{64}"))
            throw new SecurityException();
        return j;
    }
    private static final class Peer implements X509TrustManager {
        final String pin;
        Peer(String pin) {this.pin=pin;}
        public X509Certificate[] getAcceptedIssuers(){return new X509Certificate[0];}
        public void checkClientTrusted(X509Certificate[] c,String a) throws CertificateException {
            throw new CertificateException();
        }
        public void checkServerTrusted(X509Certificate[] chain,String auth) throws CertificateException {
            if (chain==null || chain.length!=1) throw new CertificateException();
            try {
                X509Certificate cert=chain[0];
                cert.checkValidity();
                if (!pin.equals(sha(cert.getEncoded()))) throw new CertificateException();
                cert.verify(cert.getPublicKey());
                if (!cert.getExtendedKeyUsage().contains("1.3.6.1.5.5.7.3.1")) throw new CertificateException();
            } catch (GeneralSecurityException e) { throw new CertificateException(e); }
        }
    }

    final SSLSocket socket;
    final DataOutputStream out;
    final DataInputStream in;
    final boolean remote;
    Channel(JSONObject route, boolean remote) throws Exception {
        this(route,remote,endpoint(route,remote));
    }
    private static InetSocketAddress endpoint(JSONObject route,boolean remote)throws Exception{
        String host=route.getString(remote?"vpn":"lan");
        if (!address(host)) throw new SecurityException();
        return new InetSocketAddress(host,route.getInt("port"));
    }
    Channel(JSONObject route,boolean remote,InetSocketAddress endpoint) throws Exception {
        this.remote=remote;
        SSLContext context=SSLContext.getInstance("TLS");
        context.init(null,new TrustManager[]{new Peer(route.getString("pin"))},null);
        socket=(SSLSocket)context.getSocketFactory().createSocket();
        try {
            socket.setEnabledProtocols(new String[]{"TLSv1.3"});
            socket.setSoTimeout(8500);
            socket.connect(endpoint,3500);
            socket.startHandshake();
            out=new DataOutputStream(socket.getOutputStream());
            in=new DataInputStream(socket.getInputStream());
        } catch(Exception e) {socket.close();throw e;}
    }
    static Channel open(JSONObject route) throws Exception {
        String mode=route.optString("mode","auto");
        if("far".equals(mode)){
            if(!address(route.optString("vpn")))throw new Refused("noVPN");
            return new Channel(route,true);
        }
        try {return new Channel(route,false);}
        catch(SSLException e){throw e;}
        catch(IOException e){
            if("near".equals(mode) || route.optString("vpn").isEmpty()) throw e;
            return new Channel(route,true);
        }
    }
    void send(JSONObject j) throws Exception {
        byte[] data=j.toString().replace("\\/","/").getBytes(UTF_8);
        if(data.length>5650000)throw new IOException();
        out.writeInt(data.length);
        out.write(data);
        out.flush();
    }
    JSONObject receive() throws Exception {
        int n=in.readInt();
        if (n<2 || n>2000000) throw new SecurityException();
        byte[] data=new byte[n];
        in.readFully(data);
        JSONObject r=new JSONObject(new String(data,UTF_8));
        if(r.has("error")) throw new Refused(r.getString("error"));
        return r;
    }
    JSONObject authenticate(String op,JSONObject route,KeyPair key) throws Exception {
        JSONObject j=new JSONObject().put("op",op).put("v",1);
        if(op.equals("pair")) j.put("token",route.getString("token"))
                .put("public",Base64.getEncoder().encodeToString(key.getPublic().getEncoded()));
        else j.put("device",route.getString("device"));
        send(j);
        String nonce=receive().getString("challenge");
        if(!nonce.matches("[a-f0-9]{64}")) throw new SecurityException();
        Signature s=Signature.getInstance("SHA256withECDSA");
        s.initSign(key.getPrivate());
        s.update(nonce.getBytes(UTF_8));
        send(new JSONObject().put("signature",Base64.getEncoder().encodeToString(s.sign())));
        JSONObject reply=receive();
        if(!op.equals("pair") && !reply.optBoolean("ok")) throw new SecurityException();
        socket.setSoTimeout(op.equals("pair")?125000:op.equals("upload")?65000:35000);
        return reply;
    }
    public void close() throws IOException {socket.close();}
}
