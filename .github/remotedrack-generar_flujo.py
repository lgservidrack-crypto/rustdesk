#!/usr/bin/env python3
"""Arma .github/workflows/remotedrack-android.yml a partir del CI de RustDesk.

El CI original (flutter-build.yml) solo se puede llamar desde otro flujo
(`workflow_call`) y compila las nueve plataformas. Acá queremos un boton que
compile **solo el APK**, asi que se extraen los cuatro trabajos que hacen falta
y se copian tal cual, sin tocarlos a mano:

    validate-update-metadata-keys  (no hace nada si no se publican metadatos)
      -> generate-bridge           (genera el puente Rust <-> Flutter)
         -> build-rustdesk-android            arm64, armv7, x86_64
            -> build-rustdesk-android-universal   el que sirve para cualquier celular

Se copian desde el archivo de verdad para no equivocarse transcribiendo: si
RustDesk cambia sus pasos, se vuelve a correr esto y listo.
"""
import yaml

ORIGEN = 'rustdesk/.github/workflows/flutter-build.yml'
DESTINO = 'rustdesk/.github/workflows/remotedrack-android.yml'
QUIERO = ['validate-update-metadata-keys', 'generate-bridge',
          'build-rustdesk-android', 'build-rustdesk-android-universal']

d = yaml.safe_load(open(ORIGEN))

nuevo = {
    'name': 'RemoteDrack - compilar APK de Android',
    # PyYAML lee la clave `on` como el booleano True (YAML 1.1); se escribe como
    # texto y al final se le saca la comilla.
    'on': {
        'workflow_dispatch': {
            'inputs': {
                # Los trabajos copiados leen estas tres entradas; con los mismos
                # nombres siguen funcionando sin tocarles una linea.
                'upload-artifact': {
                    'description': 'Dejar el APK colgado de la publicacion',
                    'type': 'boolean', 'default': True},
                'upload-tag': {
                    'description': 'Etiqueta de la publicacion',
                    'type': 'string', 'default': 'remotedrack'},
                'publish-update-metadata': {
                    'description': 'Publicar metadatos de actualizacion',
                    'type': 'boolean', 'default': False},
            }
        }
    },
    # El paso que publica el APK necesita poder escribir en el repositorio.
    'permissions': {'contents': 'write'},
    'env': d['env'],
    'jobs': {k: d['jobs'][k] for k in QUIERO},
}

# --- RemoteDrack: ademas del APK universal, el .aab que exige Google Play ---
u = nuevo['jobs']['build-rustdesk-android-universal']['steps']
b = next(x for x in u if x.get('name') == 'Build rustdesk')
b['run'] = b['run'].rstrip('\n') + """
# RemoteDrack: el mismo build, empaquetado para Google Play (.aab)
pushd flutter
flutter build appbundle --release --target-platform android-arm64,android-arm,android-x64
popd
mkdir -p signed-aab
cp ./flutter/build/app/outputs/bundle/release/app-release.aab signed-aab/RemoteDrack-${{ env.VERSION }}.aab
"""
i = next(k for k, x in enumerate(u) if x.get('name') == 'Upload Artifacts')
u[i:i] = [
  {'name': 'Firmar el .aab con la llave de RemoteDrack',
   'if': 'env.ANDROID_SIGNING_KEY != null', 'shell': 'bash',
   'env': {'K': '${{ secrets.ANDROID_SIGNING_KEY }}', 'A': '${{ secrets.ANDROID_ALIAS }}',
           'SP': '${{ secrets.ANDROID_KEY_STORE_PASSWORD }}', 'KP': '${{ secrets.ANDROID_KEY_PASSWORD }}'},
   'run': 'echo "$K" | base64 -d > /tmp/rd.jks\n'
          'jarsigner -sigalg SHA256withRSA -digestalg SHA-256 -keystore /tmp/rd.jks '
          '-storepass "$SP" -keypass "$KP" signed-aab/RemoteDrack-${{ env.VERSION }}.aab "$A"\n'
          'jarsigner -verify signed-aab/RemoteDrack-${{ env.VERSION }}.aab | tail -1\n'
          'rm -f /tmp/rd.jks\n'},
  {'name': 'Publicar el .aab', 'if': 'env.ANDROID_SIGNING_KEY != null',
   'uses': 'softprops/action-gh-release@de2c0eb89ae2a093876385947365aca7b0e5f844',
   'with': {'prerelease': True, 'tag_name': '${{ env.TAG_NAME }}',
            'files': 'signed-aab/RemoteDrack-${{ env.VERSION }}.aab\n'}},
]

texto = yaml.dump(nuevo, sort_keys=False, default_flow_style=False,
                  width=10000, allow_unicode=True)
texto = texto.replace("'on':", 'on:', 1)

with open(DESTINO, 'w') as f:
    f.write('# Generado por generar_flujo.py a partir de flutter-build.yml.\n'
            '# No editar a mano: volver a correr el script.\n')
    f.write(texto)

print(f'{DESTINO}: {len(texto.splitlines())} lineas, {len(QUIERO)} trabajos')
for k in QUIERO:
    print('  -', k, '| needs:', nuevo['jobs'][k].get('needs'))
