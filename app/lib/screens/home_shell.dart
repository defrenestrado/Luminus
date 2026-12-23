import 'dart:async';

import 'package:flutter/material.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../api.dart';
import '../mobile_mode.dart';
import '../theme.dart';
import 'assistant_screen.dart';
import 'characters_screen.dart';
import 'home_screen.dart';
import 'image_studio_screen.dart';
import 'settings_screen.dart';
import 'stories_screen.dart';

class HomeShell extends StatefulWidget {
  const HomeShell({super.key});

  @override
  State<HomeShell> createState() => _HomeShellState();
}

class _HomeShellState extends State<HomeShell> {
  int _index = 0;
  final _homeKey = GlobalKey<HomeScreenState>();
  Timer? _syncTimer;
  bool _syncing = false;
  DateTime? _lastPush;

  @override
  void initState() {
    super.initState();
    if (MobileMode.enabled) {
      _syncTimer = Timer.periodic(
        const Duration(seconds: 30),
        (_) => _autoSyncToPc(),
      );
    }
  }

  @override
  void dispose() {
    _syncTimer?.cancel();
    super.dispose();
  }

  /// Em modo celular, quando o PC volta a responder na rede, envia o
  /// progresso local para o servidor central automaticamente.
  Future<void> _autoSyncToPc() async {
    if (_syncing || !mounted) return;
    if (_lastPush != null &&
        DateTime.now().difference(_lastPush!) <
            const Duration(seconds: 60)) {
      return;
    }
    _syncing = true;
    try {
      final prefs = await SharedPreferences.getInstance();
      final pcUrl = (prefs.getString('server_url') ?? '').trim();
      if (pcUrl.isEmpty) return;
      if (!await ApiClient.serverReachable(pcUrl)) return;
      final res = await ApiClient.syncPushToPc(pcUrl);
      _lastPush = DateTime.now();
      if (!mounted) return;
      final branches = (res['branches'] as List?)?.length ?? 0;
      final suffix = branches > 0
          ? ' $branches ramificação(ões) criada(s).'
          : '';
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text('PC reconectado: progresso sincronizado.$suffix'),
        ),
      );
    } catch (_) {
      // PC ainda instavel; tenta de novo no proximo ciclo.
    } finally {
      _syncing = false;
    }
  }

  void _select(int index) {
    if (index == _index) return;
    setState(() => _index = index);
    if (index == 0) _homeKey.currentState?.refresh();
  }

  @override
  Widget build(BuildContext context) {
    final mobile = MobileMode.enabled;
    return Scaffold(
      backgroundColor: kBg,
      body: IndexedStack(
        index: _index,
        children: [
          HomeScreen(key: _homeKey, onExplore: () => _select(2)),
          const StoriesScreen(),
          const CharactersScreen(),
          if (!mobile) const ImageStudioScreen(),
          if (!mobile) const AssistantScreen(),
          const SettingsScreen(),
        ],
      ),
      bottomNavigationBar: DecoratedBox(
        decoration: const BoxDecoration(
          border: Border(top: BorderSide(color: kBorder)),
        ),
        child: NavigationBar(
          selectedIndex: _index,
          onDestinationSelected: _select,
          backgroundColor: kSurface,
          surfaceTintColor: Colors.transparent,
          indicatorColor: kPrimary.withValues(alpha: .2),
          elevation: 0,
          height: 68,
          labelBehavior: NavigationDestinationLabelBehavior.alwaysShow,
          destinations: [
            const NavigationDestination(
              icon: Icon(Icons.auto_stories_outlined),
              selectedIcon: Icon(Icons.auto_stories, color: kAccent),
              label: 'Início',
            ),
            const NavigationDestination(
              icon: Icon(Icons.menu_book_outlined),
              selectedIcon: Icon(Icons.menu_book, color: kAccent),
              label: 'Histórias',
            ),
            const NavigationDestination(
              icon: Icon(Icons.people_outline),
              selectedIcon: Icon(Icons.people, color: kAccent),
              label: 'Personagens',
            ),
            if (!mobile)
              const NavigationDestination(
                icon: Icon(Icons.palette_outlined),
                selectedIcon: Icon(Icons.palette, color: kAccent),
                label: 'Estúdio',
              ),
            if (!mobile)
              const NavigationDestination(
                icon: Icon(Icons.auto_awesome_outlined),
                selectedIcon: Icon(Icons.auto_awesome, color: kAccent),
                label: 'Luxile',
              ),
            const NavigationDestination(
              icon: Icon(Icons.settings_outlined),
              selectedIcon: Icon(Icons.settings, color: kAccent),
              label: 'Ajustes',
            ),
          ],
        ),
      ),
    );
  }
}
