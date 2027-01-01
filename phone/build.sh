#!/bin/sh
# Builds mm-launcher.apk with the distribution's Android tools (no Gradle).
set -e
cd "$(dirname "$0")"
JAR=/usr/lib/android-sdk/platforms/android-23/android.jar
# Updates must be signed with the same key, so keep keys/ safe and out of git.
if [ ! -f keys/mm.jks ]; then
    mkdir -p keys
    (umask 077; head -c 18 /dev/urandom | base64 > keys/pass)
    keytool -genkeypair -keystore keys/mm.jks -alias mm -keyalg RSA -keysize 2048 -validity 10000 \
        -dname "CN=MM Launcher" -storepass:file keys/pass -keypass:file keys/pass
fi
mkdir -p out; find out -type f -delete
mkdir -p out/classes
aapt2 compile --dir res -o out/res.zip
aapt2 link -I "$JAR" --manifest AndroidManifest.xml -A assets -o out/base.apk out/res.zip
javac -nowarn --release 8 -classpath "$JAR" -d out/classes src/in/mm/launcher/*.java
dalvik-exchange --dex --min-sdk-version=24 --output=out/classes.dex out/classes
(cd out && zip -q base.apk classes.dex)
zipalign -f 4 out/base.apk out/aligned.apk
apksigner sign --ks keys/mm.jks --ks-pass file:keys/pass --out out/mm-launcher.apk out/aligned.apk
