import 'dart:async';
import 'dart:convert';
import 'dart:io' show Platform;

import 'package:http/http.dart' as http;
import 'package:serious_python/serious_python.dart';

/// Modo celular: o aparelho roda o servidor Python local (motor do Luminus)
/// e o app fala com http://127.0.0.1:5111, sem depender do PC.
class MobileMode {
  static bool enabled = false;
  static bool ready = false;
  static String error = '';
  static int port = 5111;
  static const String localUrl = 'http://127.0.0.1:5111';

  static bool get supported => Platform.isAndroid || Platform.isIOS;

  static Future<bool> start({
    required String apiKey,
    String model = 'deepseek-flash',
  }) async {
    if (!supported) {
      error = 'Modo celular disponível apenas no app Android/iOS.';
      return false;
    }
    if (ready) return true;
    try {
      final env = <String, String>{
        'DEEPSEEK_API_KEY': apiKey.trim(),
        'LUMINUS_DEEPSEEK_MODEL': model.trim().isEmpty
            ? 'deepseek-flash'
            : model.trim(),
        'LUMINUS_DEEPSEEK_FORCE': '1',
        'LUMINUS_DEEPSEEK_THINKING': '0',
        'LUMINUS_REQUIRE_ADMIN_KEY': '0',
        'LUMINUS_RAG': '0',
        'LUMINUS_API_PORT': '$port',
      };
      // O Python roda numa thread em segundo plano; o futuro retorna quando
      // o programa termina (fica bloqueado em serve_forever), então não
      // aguardamos aqui: checamos a saúde do servidor local.
      unawaited(
        SeriousPython.run(
          appFileName: 'mobile_main.py',
          environmentVariables: env,
        ),
      );
      final deadline = DateTime.now().add(const Duration(seconds: 60));
      while (DateTime.now().isBefore(deadline)) {
        try {
          final r = await http
              .get(Uri.parse('$localUrl/api/health'))
              .timeout(const Duration(seconds: 2));
          if (r.statusCode == 200) {
            final data = jsonDecode(r.body) as Map<String, dynamic>;
            if (data['mobile'] == true) {
              ready = true;
              error = '';
              return true;
            }
          }
        } catch (_) {}
        await Future<void>.delayed(const Duration(milliseconds: 400));
      }
      error = 'O servidor local não respondeu. Reinicie o app e confira a chave.';
    } catch (e) {
      error = 'Falha ao iniciar o servidor local: $e';
    }
    return false;
  }
}
