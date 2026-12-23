import 'dart:async';

import 'package:flutter/foundation.dart' show kIsWeb;
import 'package:flutter/material.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'api.dart';
import 'deeplink.dart';
import 'mobile_mode.dart';
import 'screens/bootstrap_screen.dart';
import 'screens/splash_screen.dart';
import 'theme.dart';

Future<void> _pushPendingToPc(
  SharedPreferences prefs,
  String pcUrl,
) async {
  final key = prefs.getString('deepseek_key') ?? '';
  final model = prefs.getString('deepseek_model') ?? 'deepseek-flash';
  final ok = await MobileMode.start(apiKey: key, model: model);
  if (!ok) return;
  try {
    await ApiClient.syncPushToPc(pcUrl);
  } catch (_) {}
}

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  final prefs = await SharedPreferences.getInstance();
  ApiClient.adminKey = prefs.getString('admin_key') ?? '';
  if (kIsWeb) {
    final saved = prefs.getString('server_url');
    final host = Uri.base.host;
    ApiClient.baseUrl =
        saved ?? (host.isEmpty ? ApiClient.defaultServer : 'http://$host:5111');
  } else {
    // 1) Tenta o PC primeiro (endereço salvo + descoberta UDP).
    ApiClient.baseUrl =
        prefs.getString('server_url') ?? ApiClient.defaultServer;
    final pcUrl = await ApiClient.discover();
    final pcOnline = await ApiClient.serverReachable(pcUrl);
    if (pcOnline) {
      if (pcUrl != prefs.getString('server_url')) {
        await prefs.setString('server_url', pcUrl);
      }
      ApiClient.baseUrl = pcUrl;
      MobileMode.enabled = false;
      // Se o celular ja jogou em modo local, sobe o servidor Python em
      // segundo plano e envia o progresso pendente para o PC (sem travar
      // a abertura do app).
      if (MobileMode.supported &&
          (prefs.getBool('mobile_ever_used') ?? false) &&
          !MobileMode.ready) {
        unawaited(_pushPendingToPc(prefs, pcUrl));
      }
    } else if (MobileMode.supported) {
      // 2) PC nao respondeu: fallback automatico para o servidor no celular.
      MobileMode.enabled = true;
      ApiClient.baseUrl = MobileMode.localUrl;
      final ok = await MobileMode.start(
        apiKey: prefs.getString('deepseek_key') ?? '',
        model: prefs.getString('deepseek_model') ?? 'deepseek-flash',
      );
      if (ok) await prefs.setBool('mobile_ever_used', true);
    } else {
      // Sem PC e sem fallback (ex.: desktop sem Python embutido).
      ApiClient.baseUrl = pcUrl;
    }
  }
  final route = WidgetsBinding.instance.platformDispatcher.defaultRouteName;
  runApp(LuminusApp(initialChatId: DeepLink.chatId(route)));
}

class LuminusApp extends StatelessWidget {
  final int? initialChatId;
  const LuminusApp({super.key, this.initialChatId});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Luminus',
      debugShowCheckedModeBanner: false,
      theme: buildLuminusTheme(),
      builder: (context, child) {
        final content = child ?? const SizedBox.shrink();
        if (!kIsWeb) return content;
        return LuminusBackground(
          child: Center(
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 1100),
              child: content,
            ),
          ),
        );
      },
      home: SplashScreen(next: BootstrapScreen(initialChatId: initialChatId)),
    );
  }
}
