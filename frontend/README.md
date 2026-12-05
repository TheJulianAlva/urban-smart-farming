# urban_smart_farming

App Flutter de Urban Smart Farming.

## Compilar e instalar en Android

Requisitos: Flutter 3.44 (canal stable) y un celular con depuración USB activada.

```bash
cd frontend
flutter pub get
flutter run --release
```

La app apunta por defecto al backend desplegado en Railway
(`https://urban-smart-farming-production.up.railway.app`), así que no hay que
configurar nada. Para usar otro backend: `--dart-define=BACKEND_URL=<url>`.

Para generar solo el APK: `flutter build apk --release`
(queda en `build/app/outputs/flutter-apk/app-release.apk`).
