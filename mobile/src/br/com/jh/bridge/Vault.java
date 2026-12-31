package br.com.jh.bridge;

import android.content.Context;
import android.security.keystore.*;
import android.util.AtomicFile;
import java.io.*;
import java.security.*;
import java.nio.file.Files;
import java.nio.file.StandardCopyOption;
import javax.crypto.*;
import javax.crypto.spec.*;
import java.security.spec.ECGenParameterSpec;
import java.util.*;
import org.json.JSONObject;
import static java.nio.charset.StandardCharsets.UTF_8;

/** A chave de sessão só é liberada pela autenticação local do sistema. */
final class Vault {
    static final String WRAP="jh.wrap.v1", SIGN="jh.sign.v1", AES="AES/GCM/NoPadding";
    final File folder;
    final KeyStore keys;
    final AtomicFile wrapped;
    private byte[] secret;
    Vault(Context c) throws Exception {
        folder=new File(c.getNoBackupFilesDir(),"connect");
        if(!folder.isDirectory() && !folder.mkdir()) throw new IOException();
        keys=KeyStore.getInstance("AndroidKeyStore");
        keys.load(null);
        wrapped=file("lock");
    }
    AtomicFile file(String name) {
        if(!name.matches("[a-z0-9]{1,40}")) throw new SecurityException();
        return new AtomicFile(new File(folder,name));
    }
    static final class StorageException extends IOException {
        StorageException(IOException cause){super(cause);}
    }
    static void save(AtomicFile file,byte[] data) throws StorageException {
        // finishWrite de AtomicFile pode apenas registrar falha de rename.
        // O ACK exige um erro observável e a cópia anterior deve sobreviver.
        File base=file.getBaseFile();
        File staging=new File(base.getParentFile(),base.getName()+".writing");
        try {
            try(FileOutputStream out=new FileOutputStream(staging)){
                out.write(data);
                out.getFD().sync();
            }
            Files.move(staging.toPath(),base.toPath(),
                    StandardCopyOption.ATOMIC_MOVE,StandardCopyOption.REPLACE_EXISTING);
        } catch(IOException e) {
            throw new StorageException(e);
        } finally {
            if(staging.isFile())staging.delete();
        }
    }
    static byte[] seal(Cipher c,byte[] data) throws Exception {
        ByteArrayOutputStream bytes=new ByteArrayOutputStream();
        bytes.write(c.getIV());
        bytes.write(c.doFinal(data));
        return bytes.toByteArray();
    }
    static GCMParameterSpec iv(byte[] bytes) throws IOException {
        if(bytes.length<28) throw new IOException();
        return new GCMParameterSpec(128,bytes,0,12);
    }
    Cipher challenge() throws Exception {
        if(!keys.containsAlias(WRAP)){
            if(wrapped.getBaseFile().exists()) throw new SecurityException();
            KeyGenerator gen=KeyGenerator.getInstance("AES","AndroidKeyStore");
            gen.init(new KeyGenParameterSpec.Builder(WRAP,KeyProperties.PURPOSE_ENCRYPT|KeyProperties.PURPOSE_DECRYPT)
                    .setKeySize(256).setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                    .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                    .setUserAuthenticationRequired(true).setUserAuthenticationParameters(0,
                    KeyProperties.AUTH_BIOMETRIC_STRONG|KeyProperties.AUTH_DEVICE_CREDENTIAL).build());
            gen.generateKey();
        }
        Cipher c=Cipher.getInstance(AES);
        Key k=keys.getKey(WRAP,null);
        if(wrapped.getBaseFile().exists())c.init(Cipher.DECRYPT_MODE,k,iv(wrapped.readFully()));
        else c.init(Cipher.ENCRYPT_MODE,k);
        return c;
    }
    void unlock(Cipher c) throws Exception {
        if(wrapped.getBaseFile().exists()){
            byte[] enc=wrapped.readFully();
            secret=c.doFinal(enc,12,enc.length-12);
        } else {
            byte[] key=new byte[32];
            new SecureRandom().nextBytes(key);
            save(wrapped,seal(c,key));
            secret=key;
        }
    }
    synchronized void lock(){if(secret!=null)Arrays.fill(secret,(byte)0);secret=null;}
    synchronized boolean open(){return secret!=null;}
    synchronized KeyPair key(boolean create) throws Exception {
        if(!open()) throw new SecurityException();
        if(create) {
            KeyPairGenerator gen=KeyPairGenerator.getInstance("EC","AndroidKeyStore");
            gen.initialize(new KeyGenParameterSpec.Builder(SIGN,KeyProperties.PURPOSE_SIGN)
                .setAlgorithmParameterSpec(new ECGenParameterSpec("secp256r1"))
                .setDigests(KeyProperties.DIGEST_SHA256).setUnlockedDeviceRequired(true).build());
            return gen.generateKeyPair();
        }
        return new KeyPair(keys.getCertificate(SIGN).getPublicKey(),(PrivateKey)keys.getKey(SIGN,null));
    }
    synchronized void write(String name,byte[] bytes) throws Exception {
        Cipher c=Cipher.getInstance(AES);
        c.init(Cipher.ENCRYPT_MODE,new SecretKeySpec(secret,"AES"));
        c.updateAAD(name.getBytes(UTF_8));
        save(file(name),seal(c,bytes));
    }
    synchronized void put(String name,JSONObject data) throws Exception {write(name,data.toString().getBytes(UTF_8));}
    synchronized byte[] read(String name) throws Exception {
        byte[] enc=file(name).readFully();
        Cipher c=Cipher.getInstance(AES);
        c.init(Cipher.DECRYPT_MODE,new SecretKeySpec(secret,"AES"),iv(enc));
        c.updateAAD(name.getBytes(UTF_8));
        return c.doFinal(enc,12,enc.length-12);
    }
    synchronized JSONObject get(String name) throws Exception {
        return file(name).getBaseFile().exists()?new JSONObject(new String(read(name),UTF_8)):new JSONObject();
    }
    synchronized void clear() throws Exception {
        lock();
        keys.deleteEntry(SIGN);
        keys.deleteEntry(WRAP);
        File[] files=folder.listFiles();
        if(files==null)throw new IOException();
        for(File f:files) if(!f.delete()) throw new IOException();
    }
}
