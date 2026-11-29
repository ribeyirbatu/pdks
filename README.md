name: APK Olustur
on:
  push:
    branches: [main]
  workflow_dispatch:
jobs:
  build:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - name: Buildozer ile APK derle
        uses: ArtemSBulgakov/buildozer-action@v1
        id: buildozer
        with:
          command: buildozer android debug
          buildozer_version: stable
      - name: APK'yi yukle
        uses: actions/upload-artifact@v4
        with:
          name: ZKTimePuantaj-apk
          path: ${{ steps.buildozer.outputs.filename }}
        
