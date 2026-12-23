class MobileMode {
  static bool enabled = false;
  static bool ready = false;
  static String error = '';
  static bool get supported => false;
  static const String localUrl = 'http://127.0.0.1:5111';

  static Future<bool> start({
    required String apiKey,
    String model = 'deepseek-flash',
  }) async => false;
}
