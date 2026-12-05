/// Configuración de la app. Se versiona para que el equipo compile sin pasos extra.
/// Solo valores públicos: aquí nunca va la service role key ni otras claves secretas.
class AppConfig {
  static const supabaseUrl = 'https://ubojiqlbmwqwbofrxkea.supabase.co';

  static const supabaseAnonKey = 'sb_publishable_pcQBTOL7Tb91KXrkpgVvow_4tQ4jCFW';

  /// URL base del backend. Por defecto, el desplegado en Railway.
  /// Para usar un backend local:
  ///   --dart-define=BACKEND_URL=http://TU_IP_LOCAL:8000  (dispositivo físico)
  ///   --dart-define=BACKEND_URL=http://10.0.2.2:8000     (emulador Android)
  static const backendBaseUrl = String.fromEnvironment(
    'BACKEND_URL',
    defaultValue: 'https://urban-smart-farming-production.up.railway.app',
  );
}
