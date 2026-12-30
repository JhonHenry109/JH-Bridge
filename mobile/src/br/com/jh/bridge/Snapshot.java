package br.com.jh.bridge;

import org.json.*;
import java.util.*;
import static java.nio.charset.StandardCharsets.UTF_8;

final class Snapshot {
    static JSONObject apply(JSONObject old, JSONObject delta) throws Exception {
        if(delta.getInt("v")!=1 || delta.getInt("schema")!=1) throw new SecurityException();
        String base=delta.getString("base");
        if(!base.isEmpty() && !base.equals(old.optString("cursor"))) throw new SecurityException();
        JSONObject raw=base.isEmpty()?new JSONObject():new JSONObject(old.getJSONObject("raw").toString());
        JSONObject changes=delta.getJSONObject("put"), rev=delta.getJSONObject("revisions");
        JSONArray removed=delta.getJSONArray("delete");
        for(int i=0;i<removed.length();i++) raw.remove(removed.getString(i));
        for(Iterator<String> it=changes.keys();it.hasNext();) {
            String k=it.next();
            raw.put(k,changes.getString(k));
        }
        TreeMap<String,String> hashes=new TreeMap<>();
        for(Iterator<String> it=raw.keys();it.hasNext();) {
            String k=it.next();
            if(!k.matches("[a-zA-Z0-9]{1,32}"))throw new SecurityException();
            String h=Channel.sha(raw.getString(k).getBytes(UTF_8));
            if(!h.equals(rev.getString(k))) throw new SecurityException();
            hashes.put(k,h);
        }
        if(hashes.size()!=rev.length()) throw new SecurityException();
        StringJoiner canonical=new StringJoiner(",","{","}");
        for(Map.Entry<String,String> entry:hashes.entrySet())
            canonical.add(JSONObject.quote(entry.getKey())+":"+JSONObject.quote(entry.getValue()));
        if(!Channel.sha(canonical.toString().getBytes(UTF_8)).equals(delta.getString("cursor")))
            throw new SecurityException();
        JSONObject data=parse(raw);
        for(String k:new String[]{"finance","company","report","cash","receipts"})data.getJSONObject(k);
        for(String k:new String[]{"tips","goals","alerts","history"})data.getJSONArray(k);
        if(data.has("order")) for(int i=0;i<data.getJSONArray("order").length();i++)
            data.getJSONObject("e"+data.getJSONArray("order").getString(i));
        return new JSONObject().put("raw",raw).put("cursor",delta.getString("cursor"))
                .put("stamp",delta.getString("stamp")).put("updated",System.currentTimeMillis());
    }
    static JSONObject parse(JSONObject raw) throws Exception {
        JSONObject data=new JSONObject();
        for(Iterator<String> it=raw.keys();it.hasNext();) {
            String k=it.next();
            data.put(k,new JSONTokener(raw.getString(k)).nextValue());
        }
        return data;
    }
}
