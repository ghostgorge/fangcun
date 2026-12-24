package io.github.ghostgorge.fangcun;

import android.os.Bundle;
import android.util.Log;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.zip.ZipEntry;
import java.util.zip.ZipInputStream;

import org.libsdl.app.SDLActivity;

/**
 * SDL's activity, plus one step before it: Python wants its library as files,
 * so they are unpacked once after every installation or update.  Progress
 * lies in another folder and is not touched.
 */
public class MainActivity extends SDLActivity {

    @Override
    protected String[] getLibraries() {
        return new String[] {"python3.13", "main"};
    }

    @Override
    protected void onCreate(Bundle state) {
        try {
            unpack();
        } catch (Exception e) {
            Log.e("fangcun", "cannot unpack the game", e);
        }
        super.onCreate(state);
    }

    private void unpack() throws Exception {
        File root = new File(getFilesDir(), "game");
        File mark = new File(root, "stamp-" + getPackageManager()
                .getPackageInfo(getPackageName(), 0).lastUpdateTime);
        if (mark.exists()) {
            return;
        }
        remove(root);
        String abi = getApplicationInfo().nativeLibraryDir.endsWith("x86_64")
                ? "x86_64" : "arm64-v8a";
        unzip("game.zip", root);
        unzip("python-" + abi + ".zip", root);
        new FileOutputStream(mark).close();
        Log.i("fangcun", "unpacked for " + abi);
    }

    private void unzip(String asset, File root) throws IOException {
        byte[] buffer = new byte[1 << 16];
        String inside = root.getCanonicalPath() + File.separator;
        try (InputStream raw = getAssets().open(asset);
             ZipInputStream zip = new ZipInputStream(raw)) {
            ZipEntry entry;
            while ((entry = zip.getNextEntry()) != null) {
                File to = new File(root, entry.getName());
                if (entry.isDirectory()) {
                    continue;
                }
                if (!to.getCanonicalPath().startsWith(inside)) {
                    throw new IOException("odd name in " + asset);
                }
                to.getParentFile().mkdirs();
                try (OutputStream out = new FileOutputStream(to)) {
                    int n;
                    while ((n = zip.read(buffer)) > 0) {
                        out.write(buffer, 0, n);
                    }
                }
            }
        }
    }

    private static void remove(File f) {
        File[] inside = f.listFiles();
        if (inside != null) {
            for (File g : inside) {
                remove(g);
            }
        }
        f.delete();
    }
}
