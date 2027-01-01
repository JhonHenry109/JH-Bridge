package br.com.jh.bridge;

import android.graphics.*;
import android.content.*;
import android.database.*;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import android.provider.OpenableColumns;
import android.view.*;
import android.widget.*;
import java.io.*;
import java.nio.file.Files;
import java.security.*;
import java.security.cert.Certificate;
import java.util.*;
import javax.crypto.*;
import org.json.*;
import org.junit.*;
import org.junit.runner.RunWith;
import org.robolectric.*;
import org.robolectric.android.controller.ActivityController;
import org.robolectric.annotation.*;
import static org.junit.Assert.*;

/**
 * Isolated framework tests with a synthetic snapshot and a throwaway in-memory
 * key. These tests never authenticate a person or assert hardware security.
 */
@RunWith(RobolectricTestRunner.class)
@Config(manifest=Config.NONE,sdk=30,qualifiers="pt-rBR-w360dp-h760dp-xhdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@LooperMode(LooperMode.Mode.PAUSED)
public class AndroidUiTest {
    public static class TestStore extends KeyStoreSpi {
        static Key key;
        public Key engineGetKey(String alias,char[] passwd){return key;}
        public Certificate[] engineGetCertificateChain(String alias){return null;}
        public Certificate engineGetCertificate(String alias){return null;}
        public Date engineGetCreationDate(String alias){return new Date(0);}
        public void engineSetKeyEntry(String a,Key k,char[] p,Certificate[] c){throw new UnsupportedOperationException();}
        public void engineSetKeyEntry(String a,byte[] k,Certificate[] c){throw new UnsupportedOperationException();}
        public void engineSetCertificateEntry(String a,Certificate c){throw new UnsupportedOperationException();}
        public void engineDeleteEntry(String a){key=null;}
        public Enumeration<String> engineAliases(){return Collections.emptyEnumeration();}
        public boolean engineContainsAlias(String alias){return key!=null && alias.equals(Vault.WRAP);}
        public int engineSize(){return 1;}
        public boolean engineIsKeyEntry(String alias){return engineContainsAlias(alias);}
        public boolean engineIsCertificateEntry(String a){return false;}
        public String engineGetCertificateAlias(Certificate c){return null;}
        public void engineStore(OutputStream s,char[] p){throw new UnsupportedOperationException();}
        public void engineLoad(InputStream s,char[] p){}
    }
    ActivityController<Main> controller;
    Main m;
    JSONObject snapshot;
    @Before public void setup() throws Exception {
        Provider provider=new Provider("BridgeLab","1.0","Ephemeral key for tests only"){};
        provider.put("KeyStore.AndroidKeyStore",TestStore.class.getName());
        Security.insertProviderAt(provider,1);
        KeyGenerator gen=KeyGenerator.getInstance("AES");gen.init(256);
        TestStore.key=gen.generateKey();
        controller=Robolectric.buildActivity(Main.class);
        m=controller.get();
        m.setTheme(android.R.style.Theme_Material_Light_NoActionBar);
        controller.create();
        assertNotNull(m.vault);
        m.vault.unlock(m.vault.challenge());
        controller.start().resume().visible();
        JSONObject packet=new JSONObject(Files.readString(java.nio.file.Path.of(System.getProperty("lab"),"snapshot.json")));
        snapshot=Snapshot.apply(new JSONObject(),packet);
        assertTrue(Snapshot.parse(snapshot.getJSONObject("raw")).getJSONObject("company").getBoolean("demo"));
        m.cache=snapshot;
        m.data=Snapshot.parse(snapshot.getJSONObject("raw"));
        m.queue=new JSONObject();
        m.route=new JSONObject().put("device",UUID.randomUUID().toString().replace("-","")).put("lan","10.0.2.2")
                .put("vpn","").put("files",true);
        m.status="Computador indisponível";
        m.active=true;
    }
    @After public void tearDown(){
        if(m!=null && m.vault!=null)m.vault.lock();
        TestStore.key=null;
        Security.removeProvider("BridgeLab");
    }
    String labels(View v){
        if(v instanceof TextView)return ((TextView)v).getText()+"\n";
        if(!(v instanceof ViewGroup))return "";
        StringBuilder b=new StringBuilder();
        ViewGroup group=(ViewGroup)v;
        for(int i=0;i<group.getChildCount();i++)b.append(labels(group.getChildAt(i)));
        return b.toString();
    }
    String render(int tab,String name)throws Exception {
        m.tab=tab;
        m.home();
        View v=m.getWindow().getDecorView();
        int w=m.getResources().getDisplayMetrics().widthPixels;
        int h=m.getResources().getDisplayMetrics().heightPixels;
        v.measure(View.MeasureSpec.makeMeasureSpec(w,View.MeasureSpec.EXACTLY),
                  View.MeasureSpec.makeMeasureSpec(h,View.MeasureSpec.EXACTLY));
        v.layout(0,0,w,h);
        String s=labels(v);
        assertFalse(s.contains("Não foi possível exibir"));
        if(name!=null){
            assertTrue(m.data.getJSONObject("company").getBoolean("demo"));
            Bitmap b=Bitmap.createBitmap(w,h,Bitmap.Config.ARGB_8888);
            v.draw(new Canvas(b));
            try(OutputStream out=Files.newOutputStream(java.nio.file.Path.of(System.getProperty("lab"),name+".png"))){
                assertTrue(b.compress(Bitmap.CompressFormat.PNG,100,out));
            }
            b.recycle();
            System.out.println("VIEW "+name+" "+w+"x"+h);
        }
        return s;
    }
    @Test public void dashboard()throws Exception{
        String s=render(0,"overview");
        assertTrue(s.contains("Mercado Oliveira"));
        assertTrue(s.contains("400,00"));
        assertTrue(s.contains("4.000,00"));
        assertTrue(s.contains("Não informado"));
        assertTrue(s.contains("Cópia local"));
        assertTrue(s.contains("Última sincronização"));
        assertTrue(render(1,"finance").contains("Movimentos recentes"));
        assertTrue(render(2,"analysis").contains("Metas"));
        assertTrue(render(3,"files").contains("Escolher arquivo"));
        assertTrue(render(4,null).contains("Desvincular"));
    }
    @Test public void offline()throws Exception{
        m.vault.put("snapshot",snapshot);
        byte[] bytes=m.vault.file("snapshot").readFully();
        assertFalse(new String(bytes,java.nio.charset.StandardCharsets.UTF_8).contains("Mercado Oliveira"));
        m.vault.lock();
        assertFalse(m.vault.open());
        Vault v=new Vault(m);v.unlock(v.challenge());
        assertEquals(snapshot.getString("cursor"),v.get("snapshot").getString("cursor"));
        bytes[bytes.length-1]^=1;
        Vault.save(v.file("snapshot"),bytes);
        try{v.get("snapshot");fail("corrupt");} catch(GeneralSecurityException expected){}
    }
    @Test public void queuePersistence()throws Exception{
        String id=UUID.randomUUID().toString().replace("-","");
        byte[] bytes="data;valor\n2026-11-01;23\n".getBytes();
        m.vault.write(id,bytes);
        JSONObject q=new JSONObject().put(id,new JSONObject().put("state","pending").put("name","Tabela.csv")
                .put("size",bytes.length).put("sha",Channel.sha(bytes)));
        m.vault.put("queue",q);
        m.vault.lock();
        Vault v=new Vault(m);v.unlock(v.challenge());
        m.vault=v;
        m.files=new Transfers(v);
        m.queue=v.get("queue");
        assertArrayEquals(bytes,v.read(id));
        String label=render(3,"queued");
        assertTrue(label.contains("Pendente"));
        assertFalse(label.contains("Recebido"));
        m.files.change(id,"cancelled");
        assertFalse(v.file(id).getBaseFile().exists());
        assertEquals("cancelled",v.get("queue").getJSONObject(id).getString("state"));
    }
    public static class Document extends ContentProvider {
        File file;
        String name="Movimentos.csv";
        public boolean onCreate(){return true;}
        public String getType(Uri uri){return "text/csv";}
        public Cursor query(Uri uri,String[] columns,String where,String[] args,String sort){
            MatrixCursor c=new MatrixCursor(new String[]{OpenableColumns.DISPLAY_NAME});
            c.addRow(new Object[]{name});
            return c;
        }
        public ParcelFileDescriptor openFile(Uri uri,String mode)throws FileNotFoundException{
            return ParcelFileDescriptor.open(file,ParcelFileDescriptor.MODE_READ_ONLY);
        }
        public Uri insert(Uri uri,ContentValues v){throw new UnsupportedOperationException();}
        public int update(Uri uri,ContentValues v,String w,String[] a){throw new UnsupportedOperationException();}
        public int delete(Uri uri,String w,String[] a){throw new UnsupportedOperationException();}
    }
    @Test public void documentPicker()throws Exception{
        m.pick();
        Intent i=Shadows.shadowOf(m).getNextStartedActivityForResult().intent;
        assertEquals(Intent.ACTION_OPEN_DOCUMENT,i.getAction());
        assertTrue(i.hasCategory(Intent.CATEGORY_OPENABLE));
        assertTrue(Arrays.asList(i.getStringArrayExtra(Intent.EXTRA_MIME_TYPES)).contains("text/csv"));
        Document provider=Robolectric.setupContentProvider(Document.class,"br.com.jh.lab");
        provider.file=new File(m.getCacheDir(),"sample");
        byte[] bytes="data;valor\n2026-11-01;10\n".getBytes();
        Files.write(provider.file.toPath(),bytes);
        Uri uri=Uri.parse("content://br.com.jh.lab/doc");
        ContentResolver resolver=m.getContentResolver();
        m.files.add(resolver,uri);
        JSONObject q=m.vault.get("queue");
        assertEquals(1,q.length());
        String id=q.keys().next();
        assertArrayEquals(bytes,m.vault.read(id));
        assertEquals("pending",q.getJSONObject(id).getString("state"));
        for(String name:new String[]{"Movimentos.csv","../fora.csv","script.exe","a..csv"}){
            provider.name=name;
            try{m.files.add(resolver,uri);fail("duplicate or invalid");}catch(IOException expected){}
        }
        provider.name="Grande.csv";
        try(RandomAccessFile large=new RandomAccessFile(provider.file,"rw")){large.setLength(Transfers.LIMIT+1);}
        try{m.files.add(resolver,uri);fail("large file");}catch(IOException expected){}
        assertEquals(1,m.vault.get("queue").length());
    }
    @Test public void backgroundLocksData()throws Exception{
        assertTrue(render(0,null).contains("Mercado Oliveira"));
        assertTrue((m.getWindow().getAttributes().flags & WindowManager.LayoutParams.FLAG_SECURE)!=0);
        controller.pause().stop();
        assertFalse(m.vault.open());
        assertNull(m.data);
        assertNull(m.route);
        assertNull(m.cache);
        assertNull(m.queue);
        assertFalse(labels(m.getWindow().getDecorView()).contains("Mercado Oliveira"));
    }
    @Test public void revokedStopsRetries()throws Exception{
        m.failed(new Channel.Refused("revoked"));
        assertTrue(m.stopped);
        assertTrue(render(0,null).contains("Dispositivo revogado"));
        m.syncNow();
        assertFalse(m.busy);
        m.failed(new javax.net.ssl.SSLException("invalid"));
        assertTrue(m.stopped);
        assertTrue(render(0,null).contains("Erro de segurança"));
    }
    @Test public void writeFailurePreservesCopy()throws Exception{
        m.vault.put("snapshot",snapshot);
        File staging=new File(m.vault.folder,"snapshot.writing");
        assertTrue(staging.mkdir());
        try {
            m.vault.put("snapshot",new JSONObject());
            fail("Write must report failure");
        }catch(Vault.StorageException expected){}
        assertEquals(snapshot.getString("cursor"),m.vault.get("snapshot").getString("cursor"));
        assertTrue(staging.delete());
    }
    @Test public void receiptRequiresCommit()throws Exception{
        String id=UUID.randomUUID().toString().replace("-","");
        m.vault.write(id,new byte[]{1,2,3});
        m.vault.put("queue",new JSONObject().put(id,new JSONObject().put("state","pending")));
        File staging=new File(m.vault.folder,"queue.writing");
        assertTrue(staging.mkdir());
        JSONObject receipt=new JSONObject().put(id,"received");
        try {
            m.files.reconcile(receipt);
            fail("Queue must report failure");
        }catch(Vault.StorageException expected){}
        assertTrue(m.vault.file(id).getBaseFile().exists());
        assertEquals("pending",m.vault.get("queue").getJSONObject(id).getString("state"));
        assertTrue(staging.delete());
        m.files.reconcile(receipt);
        assertFalse(m.vault.file(id).getBaseFile().exists());
        assertEquals("received",m.vault.get("queue").getJSONObject(id).getString("state"));
    }
    @Test public void hiddenAndRestricted()throws Exception{
        m.hidden=true;
        m.route.put("files",false);
        assertFalse(render(0,null).contains("400,00"));
        assertFalse(render(1,null).contains("4.000,00"));
        assertFalse(render(3,null).contains("Escolher arquivo"));
        assertFalse(render(2,null).contains("Relatório do período"));
    }
    @Test public void unpaired()throws Exception{
        m.route=new JSONObject();m.status="Não configurado";
        assertTrue(render(0,"pair").contains("Ler QR do computador"));
        assertFalse(labels(m.body).contains("Mercado Oliveira"));
    }
    @Test @Config(qualifiers="pt-rBR-w320dp-h568dp-hdpi")
    public void small()throws Exception{assertTrue(render(0,"small").contains("R$"));}
    @Test @Config(qualifiers="pt-rBR-w840dp-h480dp-land-mdpi")
    public void landscape()throws Exception{assertTrue(render(0,"wide").contains("R$"));}
    Button findButton(View view,String prefix){
        if(view instanceof Button && ((Button)view).getText().toString().startsWith(prefix))return (Button)view;
        if(view instanceof ViewGroup){
            ViewGroup group=(ViewGroup)view;
            for(int i=0;i<group.getChildCount();i++){
                Button result=findButton(group.getChildAt(i),prefix);
                if(result!=null)return result;
            }
        }
        return null;
    }
    @Test public void authorizedMenus()throws Exception{
        render(0,null);
        Button business=findButton(m.body,"Mercado Oliveira");
        assertNotNull(business);business.performClick();
        android.app.AlertDialog dialog=org.robolectric.shadows.ShadowAlertDialog.getLatestAlertDialog();
        assertEquals(2,dialog.getListView().getCount());
        assertEquals("Loja de ensaio",dialog.getListView().getItemAtPosition(1));
        dialog.dismiss();
        findButton(m.body,m.data.getJSONObject("company").getString("period")).performClick();
        dialog=org.robolectric.shadows.ShadowAlertDialog.getLatestAlertDialog();
        assertEquals("Último mês com registros",dialog.getListView().getItemAtPosition(0));
        assertEquals("outubro de 2026",dialog.getListView().getItemAtPosition(2));
        dialog.dismiss();
        render(4,null);
        findButton(m.body,"Conexão  ·").performClick();
        dialog=org.robolectric.shadows.ShadowAlertDialog.getLatestAlertDialog();
        assertEquals(3,dialog.getListView().getCount());
        assertTrue(dialog.getListView().getItemAtPosition(2).toString().contains("Longe"));
        dialog.dismiss();
    }
    @Test public void introCanBeSkippedAndDoesNotShowBusiness(){
        Main.Intro intro=m.new Intro();
        assertTrue(intro.getContentDescription().toString().contains("pular"));
        intro.time=.8f;
        intro.layout(0,0,360,640);
        Bitmap image=Bitmap.createBitmap(360,640,Bitmap.Config.ARGB_8888);
        intro.draw(new Canvas(image));
        assertEquals(Main.GREEN,image.getPixel(1,1));
        intro.performClick();
        assertTrue(intro.ended);
        image.recycle();
    }
    @Test public void previousDesktopHasNoSelectors()throws Exception{
        m.data.remove("selection");
        assertTrue(render(0,null).contains("Atualize o Bridge no PC"));
        assertNull(findButton(m.body,"Mercado Oliveira"));
    }
}
