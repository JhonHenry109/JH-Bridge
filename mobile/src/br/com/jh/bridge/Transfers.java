package br.com.jh.bridge;

import android.content.*;
import android.database.Cursor;
import android.net.Uri;
import android.provider.OpenableColumns;
import java.io.*;
import java.util.*;
import org.json.*;

final class Transfers {
    static final int LIMIT=4194304;
    final Vault vault;
    Transfers(Vault v){vault=v;}

    void add(ContentResolver resolver,Uri uri) throws Exception {
        add(resolver,uri,"","");
    }

    void add(ContentResolver resolver,Uri uri,String scope,String company) throws Exception {
        if(!"content".equals(uri.getScheme()))throw new IOException();
        String name=null;
        try(Cursor c=resolver.query(uri,new String[]{OpenableColumns.DISPLAY_NAME},null,null,null)){
            if(c!=null && c.moveToFirst())name=c.getString(0);
        }
        if(name==null || !name.matches("(?iu)[\\p{L}\\d_][\\p{L}\\d_ .()-]{0,93}\\.(pdf|xlsx|csv|jpe?g|png)")
                || name.contains(".."))throw new IOException();
        byte[] data;
        try(InputStream in=resolver.openInputStream(uri);ByteArrayOutputStream out=new ByteArrayOutputStream()){
            byte[] buf=new byte[32768];
            for(int n;(n=in.read(buf))!=-1;){
                if(n+out.size()>LIMIT)throw new IOException();
                out.write(buf,0,n);
            }
            data=out.toByteArray();
        }
        JSONObject q=vault.get("queue");
        int total=data.length;
        String sha=Channel.sha(data);
        for(Iterator<String> it=q.keys();it.hasNext();){
            JSONObject entry=q.getJSONObject(it.next());
            String state=entry.getString("state");
            if(state.equals("failed") || state.equals("pending"))total+=entry.getInt("size");
            if(scope.equals(entry.optString("scope")) && !state.equals("cancelled") && sha.equals(entry.getString("sha")))throw new IOException();
        }
        if(data.length==0 || total>5*LIMIT || q.length()>=100)throw new IOException();
        String id=UUID.randomUUID().toString().replace("-","");
        vault.write(id,data);
        JSONObject item=new JSONObject().put("state","pending").put("name",name)
                .put("scope",scope).put("company",company).put("size",data.length).put("sha",sha);
        vault.put("queue",q.put(id,item));
    }

    void change(String id,String state) throws Exception {
        JSONObject q=vault.get("queue");
        q.getJSONObject(id).put("state",state);
        vault.put("queue",q);
        if(state.equals("cancelled"))vault.file(id).delete();
    }

    void reconcile(JSONObject receipts) throws Exception {
        JSONObject q=vault.get("queue");
        List<String> confirmed=new ArrayList<>();
        for(Iterator<String> it=q.keys();it.hasNext();){
            String id=it.next();
            JSONObject j=q.getJSONObject(id);
            String status=receipts.optString(j.optString("receipt",id),"");
            if(!status.isEmpty()){
                j.put("state",status);
                confirmed.add(id);
            }
        }
        if(!confirmed.isEmpty()){
            vault.put("queue",q);
            for(String id:confirmed)vault.file(id).delete();
        }
    }

    boolean sendOne(JSONObject route) throws Exception {
        JSONObject q=vault.get("queue");
        for(Iterator<String> it=q.keys();it.hasNext();){
            String id=it.next();
            JSONObject item=q.getJSONObject(id);
            if(!item.getString("state").equals("pending")) continue;
            try(Channel conn=Channel.open(route)){
                conn.authenticate("upload",route,vault.key(false));
                String data=Base64.getEncoder().encodeToString(vault.read(id));
                conn.send(new JSONObject().put("name",item.getString("name")).put("id",id)
                        .put("scope",item.optString("scope")).put("sha",item.getString("sha")).put("content",data));
                JSONObject ack=conn.receive();
                if(!ack.getString("sha").equals(item.getString("sha")))throw new SecurityException();
                item.put("receipt",ack.getString("id")).put("state",ack.getString("status"));
                vault.put("queue",q);
                vault.file(id).delete();
            }catch(Channel.Refused e){
                String reason=e.getMessage();
                if(!Arrays.asList("denied","scope","invalidFile","full","filename","validationTimeout").contains(reason))throw e;
                item.put("state","failed").put("reason",reason);
                vault.put("queue",q);
            }
            return true;
        }
        return false;
    }
}
