import 'package:flutter/material.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../api.dart';
import '../local_files.dart';
import '../mobile_mode.dart';
import '../theme.dart';
import '../updater.dart';
import '../widgets/game_icon.dart';
import 'places_screen.dart';

class SettingsScreen extends StatefulWidget {
  const SettingsScreen({super.key});

  @override
  State<SettingsScreen> createState() => _SettingsScreenState();
}

class _SettingsScreenState extends State<SettingsScreen> {
  late final TextEditingController _url;
  late final TextEditingController _adminKey;
  late final TextEditingController _deepseekKey;
  late final TextEditingController _deepseekModel;
  bool _localMode = false;
  String _localStatus = '';
  bool _syncBusy = false;
  String _syncStatus = '';
  String _status = '';
  String _adminStatus = '';
  String _updateInfo = 'Verificando servidor de APK...';
  String _updateStatus = '';
  bool _downloading = false;
  double _progress = 0;
  List<World> _worlds = [];
  int? _worldId;
  bool _loadingWorlds = false;
  bool _packBusy = false;
  bool _includeSessions = true;
  String _packStatus = '';
  ManaInfo? _mana;
  bool _claimingMana = false;
  double _textScale = 1.0;
  String _perfStatus = '';
  bool _perfLoading = false;
  Map<String, dynamic>? _perf;

  @override
  void initState() {
    super.initState();
    _url = TextEditingController(text: ApiClient.baseUrl);
    _adminKey = TextEditingController(text: ApiClient.adminKey);
    _deepseekKey = TextEditingController();
    _deepseekModel = TextEditingController(text: 'deepseek-flash');
    _loadLocalPrefs();
    _loadUpdateInfo();
    _loadWorlds();
    _loadMana();
    _loadTextScale();
  }

  Future<void> _loadTextScale() async {
    final p = await SharedPreferences.getInstance();
    if (mounted) {
      setState(() => _textScale = p.getDouble('text_scale') ?? 1.0);
    }
  }

  Future<void> _setTextScale(double value) async {
    setState(() => _textScale = value);
    final p = await SharedPreferences.getInstance();
    await p.setDouble('text_scale', value);
  }

  Future<void> _loadMana() async {
    try {
      final mana = await ApiClient.mana();
      if (mounted) setState(() => _mana = mana);
    } catch (_) {}
  }

  Future<void> _claimMana() async {
    if (_claimingMana) return;
    setState(() => _claimingMana = true);
    try {
      final mana = await ApiClient.claimDailyMana();
      if (!mounted) return;
      setState(() => _mana = mana);
      ScaffoldMessenger.of(
        context,
      ).showSnackBar(const SnackBar(content: Text('Mana diária resgatada.')));
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text(e is String ? e : ApiClient.friendly(e))),
        );
      }
    } finally {
      if (mounted) setState(() => _claimingMana = false);
    }
  }

  Widget _manaCard() {
    final mana = _mana;
    final balance = mana?.balance ?? 0;
    final available = mana?.dailyAvailable ?? false;
    final daily = mana?.dailyAmount ?? 40;
    final hours = mana == null ? 0 : (mana.nextDailyIn / 3600).ceil();
    return Container(
      padding: const EdgeInsets.all(18),
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(22),
        gradient: const LinearGradient(
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
          colors: [Color(0xFF3A2A78), Color(0xFF1A1536)],
        ),
        border: Border.all(color: kBorder),
      ),
      child: Row(
        children: [
          Container(
            width: 46,
            height: 46,
            decoration: BoxDecoration(
              shape: BoxShape.circle,
              color: kAccent.withValues(alpha: .16),
              border: Border.all(color: kAccent.withValues(alpha: .45)),
            ),
            child: const GameIcon('magic-potion', size: 24, color: kAccent),
          ),
          const SizedBox(width: 14),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  '$balance',
                  style: const TextStyle(
                    fontSize: 22,
                    fontWeight: FontWeight.w800,
                    color: kAccent,
                    height: 1.1,
                  ),
                ),
                Text(
                  available
                      ? 'Mana disponível · resgate diário pronto'
                      : hours > 0
                      ? 'Mana · próximo resgate em ${hours}h'
                      : 'Mana',
                  style: const TextStyle(color: kMuted, fontSize: 11.5),
                ),
              ],
            ),
          ),
          const SizedBox(width: 8),
          available
              ? FilledButton(
                  onPressed: _claimingMana ? null : _claimMana,
                  style: FilledButton.styleFrom(
                    backgroundColor: kAccent,
                    foregroundColor: kBg,
                    padding: const EdgeInsets.symmetric(
                      horizontal: 14,
                      vertical: 10,
                    ),
                  ),
                  child: _claimingMana
                      ? const SizedBox(
                          width: 16,
                          height: 16,
                          child: CircularProgressIndicator(strokeWidth: 2),
                        )
                      : Text('+$daily'),
                )
              : const Icon(Icons.hourglass_bottom, color: kMuted, size: 20),
        ],
      ),
    );
  }

  @override
  void dispose() {
    _url.dispose();
    _adminKey.dispose();
    _deepseekKey.dispose();
    _deepseekModel.dispose();
    super.dispose();
  }

  Future<void> _loadLocalPrefs() async {
    final p = await SharedPreferences.getInstance();
    final key = p.getString('deepseek_key') ?? '';
    final model = p.getString('deepseek_model') ?? 'deepseek-flash';
    if (!mounted) return;
    setState(() {
      _localMode = MobileMode.enabled;
      _deepseekKey.text = key;
      _deepseekModel.text = model;
      if (MobileMode.enabled) {
        _url.text = p.getString('server_url') ?? ApiClient.defaultServer;
      }
      if (!MobileMode.supported) {
        _localStatus =
            'Fallback no aparelho disponível no APK Android; no navegador '
            'o app usa o servidor do PC.';
      } else if (MobileMode.ready) {
        _localStatus = MobileMode.enabled
            ? 'PC offline: usando o servidor local em ${MobileMode.localUrl}.'
            : 'Servidor local pronto para sincronizar e como fallback.';
      } else if (MobileMode.enabled) {
        _localStatus = MobileMode.error.isNotEmpty
            ? MobileMode.error
            : 'Servidor local ainda iniciando...';
      } else {
        _localStatus =
            'O app tenta o PC primeiro. Se ele não responder, cai sozinho '
            'para o servidor local do aparelho (sem imagem/vídeo/voz do PC).';
      }
    });
  }

  String _normalizedPcUrl() {
    var url = _url.text.trim();
    if (url.isEmpty) return '';
    if (!url.startsWith('http')) url = 'http://$url';
    return url;
  }

  Future<void> _syncPull() async {
    final pcUrl = _normalizedPcUrl();
    if (pcUrl.isEmpty) {
      setState(() => _syncStatus = 'Informe o endereço do PC em Conexão.');
      return;
    }
    setState(() {
      _syncBusy = true;
      _syncStatus = 'Preparando servidor local e recebendo dados do PC...';
    });
    try {
      if (!await _ensureLocalServer()) return;
      final res = await ApiClient.syncPullFromPc(pcUrl);
      final prefs = await SharedPreferences.getInstance();
      await prefs.setBool('mobile_ever_used', true);
      if (!mounted) return;
      final media = (res['media'] as Map?) ?? const {};
      setState(() {
        _syncStatus =
            'Do PC: ${res['worlds'] ?? 0} mundo(s), '
            '${res['characters'] ?? 0} personagem(ns), '
            '${res['stories'] ?? 0} história(s), '
            '${res['sessions'] ?? 0} sessão(ões) nova(s), '
            '${res['messages'] ?? 0} mensagem(ns). '
            'Imagens baixadas: ${media['downloaded'] ?? 0}, '
            'já no celular: ${media['skipped'] ?? 0}.';
      });
    } catch (e) {
      if (mounted) {
        setState(() => _syncStatus = e is String ? e : 'Falhou: $e');
      }
    } finally {
      if (mounted) setState(() => _syncBusy = false);
    }
  }

  Future<void> _syncPush() async {
    final pcUrl = _normalizedPcUrl();
    if (pcUrl.isEmpty) {
      setState(() => _syncStatus = 'Informe o endereço do PC em Conexão.');
      return;
    }
    setState(() {
      _syncBusy = true;
      _syncStatus = 'Enviando progresso do celular ao PC...';
    });
    try {
      if (!await _ensureLocalServer()) return;
      final res = await ApiClient.syncPushToPc(pcUrl);
      if (!mounted) return;
      final branches = (res['branches'] as List?)?.length ?? 0;
      final updated =
          (res['updated_sessions'] as List?)?.length ?? 0;
      setState(() {
        _syncStatus =
            'Enviado ao PC: ${res['sessions'] ?? 0} sessão(ões) nova(s), '
            '${res['messages'] ?? 0} mensagem(ns), '
            '$updated sessão(ões) atualizada(s). '
            'Ramificações criadas por conflito: $branches.';
      });
    } catch (e) {
      if (mounted) {
        setState(() => _syncStatus = e is String ? e : 'Falhou: $e');
      }
    } finally {
      if (mounted) setState(() => _syncBusy = false);
    }
  }

  Future<void> _saveLocalMode() async {
    final key = _deepseekKey.text.trim();
    final model = _deepseekModel.text.trim().isEmpty
        ? 'deepseek-flash'
        : _deepseekModel.text.trim();
    if (key.isEmpty) {
      setState(() {
        _localStatus =
            'Informe a chave da DeepSeek para o fallback funcionar sem o PC.';
      });
      return;
    }
    final p = await SharedPreferences.getInstance();
    await p.setString('deepseek_key', key);
    await p.setString('deepseek_model', model);
    if (!mounted) return;
    setState(() {
      _localStatus =
          'Chave salva. Reinicie o app para o servidor local usar a nova chave.';
    });
  }

  Future<bool> _ensureLocalServer() async {
    if (MobileMode.ready) return true;
    if (!MobileMode.supported) {
      setState(() {
        _syncStatus = 'Sincronizar pelo aparelho só no APK Android.';
      });
      return false;
    }
    final p = await SharedPreferences.getInstance();
    final key = p.getString('deepseek_key') ?? _deepseekKey.text.trim();
    final model = p.getString('deepseek_model') ?? 'deepseek-flash';
    final ok = await MobileMode.start(apiKey: key, model: model);
    if (!ok && mounted) {
      setState(() {
        _syncStatus = MobileMode.error.isNotEmpty
            ? MobileMode.error
            : 'Não foi possível subir o servidor local.';
      });
    }
    return ok;
  }

  Future<void> _save() async {
    var url = _url.text.trim();
    if (url.isEmpty) return;
    if (!url.startsWith('http')) url = 'http://$url';
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString('server_url', url);
    if (!MobileMode.enabled) ApiClient.baseUrl = url;
    if (!mounted) return;
    setState(
      () => _status = MobileMode.enabled
          ? 'Servidor do PC salvo para sincronizar.'
          : 'Servidor salvo.',
    );
  }

  Future<void> _test() async {
    setState(() => _status = 'Testando...');
    try {
      final h = await ApiClient.health();
      if (h['mobile'] == true) {
        final ds = (h['deepseek'] as Map?) ?? const {};
        setState(
          () => _status =
              'Servidor local ativo — DeepSeek '
              '${ds['configured'] == true ? 'configurada' : 'sem chave'} '
              '(${ds['model'] ?? 'deepseek-flash'}).',
        );
        return;
      }
      final models = (h['models'] as List?)?.length ?? 0;
      final art = (h['art'] as Map?) ?? const {};
      final artInfo = art['deepseek'] == true
          ? 'DeepSeek ON'
          : 'DeepSeek OFF (prompt local)';
      setState(
        () => _status = h['ollama'] == true
            ? 'Conectado — Ollama online, $models modelos. Arte: $artInfo. Padrão: ${h['default_model']}'
            : 'Servidor respondeu, mas Ollama offline. Arte: $artInfo.',
      );
    } catch (e) {
      setState(() => _status = 'Falhou: $e');
    }
  }

  Future<void> _discover() async {
    setState(() => _status = 'Procurando servidor...');
    final url = await ApiClient.discover();
    _url.text = url;
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString('server_url', url);
    if (!mounted) return;
    setState(() => _status = 'Usando: $url');
  }

  Future<void> _saveAdminKey() async {
    final key = _adminKey.text.trim();
    final prefs = await SharedPreferences.getInstance();
    if (key.isEmpty) {
      await prefs.remove('admin_key');
      ApiClient.adminKey = '';
      if (mounted) setState(() => _adminStatus = 'Chave removida.');
      return;
    }
    await prefs.setString('admin_key', key);
    ApiClient.adminKey = key;
    if (!mounted) return;
    setState(() => _adminStatus = 'Chave salva. Verificando...');
    try {
      final st = await ApiClient.authStatus();
      if (!mounted) return;
      final required = st['required'] == true;
      final valid = st['valid'] == true;
      setState(() {
        _adminStatus = !required
            ? 'Chave salva. O servidor ainda não exige chave.'
            : valid
            ? 'Chave salva e válida. A API está protegida.'
            : 'Chave salva, mas não confere com o servidor.';
      });
    } catch (_) {
      if (mounted) {
        setState(() => _adminStatus = 'Chave salva.');
      }
    }
  }

  Future<void> _loadPerf() async {
    if (_perfLoading) return;
    setState(() {
      _perfLoading = true;
      _perfStatus = 'Lendo...';
    });
    try {
      final h = await ApiClient.health();
      final ds = (h['deepseek'] as Map?)?.cast<String, dynamic>() ?? {};
      final usage =
          (ds['usage'] as Map?)?.cast<String, dynamic>() ?? const {};
      final metricsMap =
          (h['metrics'] as Map?)?.cast<String, dynamic>() ?? const {};
      final timings =
          (metricsMap['timings'] as Map?)?.cast<String, dynamic>() ?? const {};
      final planner =
          (h['planner'] as Map?)?.cast<String, dynamic>() ?? const {};
      final summarize =
          (h['summarize'] as Map?)?.cast<String, dynamic>() ?? const {};
      if (!mounted) return;
      setState(() {
        _perf = {
          'deepseek': ds,
          'usage': usage,
          'timings': timings,
          'planner': planner,
          'summarize': summarize,
        };
        _perfStatus = '';
      });
    } catch (e) {
      if (mounted) setState(() => _perfStatus = 'Falhou: $e');
    } finally {
      if (mounted) setState(() => _perfLoading = false);
    }
  }

  String _fmtNum(dynamic v) {
    if (v is num) {
      if (v == v.roundToDouble()) return v.toInt().toString();
      return v.toStringAsFixed(v.abs() < 1 ? 3 : 1);
    }
    return '${v ?? 0}';
  }

  Widget _perfCard() {
    final perf = _perf;
    final usage = (perf?['usage'] as Map?) ?? const {};
    final timings = (perf?['timings'] as Map?) ?? const {};
    final ds = (perf?['deepseek'] as Map?) ?? const {};
    final planner = (perf?['planner'] as Map?) ?? const {};
    final summarize = (perf?['summarize'] as Map?) ?? const {};
    final prompt = (usage['prompt_tokens'] as num?)?.toDouble() ?? 0;
    final hit = (usage['cache_hit_tokens'] as num?)?.toDouble() ?? 0;
    final cachePct = prompt > 0 ? (hit / prompt * 100).round() : 0;
    final ttft = (timings['first_token_seconds'] as Map?) ?? const {};
    final plannerT = (timings['planner_seconds'] as Map?) ?? const {};
    final cost = (usage['cost_usd'] as num?)?.toDouble() ?? 0;
    final mode = (planner['mode'] ?? 'always').toString();
    final autoSummary = summarize['auto'] == true ? 'ON' : 'OFF';
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Row(
              children: [
                const Expanded(
                  child: Text(
                    'Desempenho e custo',
                    style: TextStyle(
                      fontSize: 15,
                      fontWeight: FontWeight.w600,
                    ),
                  ),
                ),
                TextButton.icon(
                  onPressed: _perfLoading ? null : _loadPerf,
                  icon: const Icon(Icons.refresh, size: 18),
                  label: Text(_perfLoading ? 'Lendo...' : 'Atualizar'),
                ),
              ],
            ),
            if (perf == null)
              const Text(
                'Toque em Atualizar para ver tokens, cache da DeepSeek e tempo até a primeira palavra.',
                style: TextStyle(color: kMuted, fontSize: 12.5, height: 1.4),
              )
            else ...[
              Text(
                'DeepSeek: ${ds['model'] ?? 'deepseek-flash'} · '
                'cache ${_fmtNum(prompt)} tokens ($cachePct% reaproveitado)\n'
                'Turno: ${_fmtNum(ttft['avg'])}s até a 1ª palavra · '
                'planner ${_fmtNum(plannerT['avg'])}s (modo $mode)\n'
                'Tokens: ${_fmtNum(usage['prompt_tokens'])} entrada / '
                '${_fmtNum(usage['completion_tokens'])} saída · '
                'custo aprox. US\$ ${cost.toStringAsFixed(4)}\n'
                'Resumo automático: $autoSummary',
                style: const TextStyle(color: kMuted, fontSize: 12.5, height: 1.5),
              ),
              if (timings['first_token_seconds'] != null)
                Padding(
                  padding: const EdgeInsets.only(top: 6),
                  child: Text(
                    'Turnos medidos: ${_fmtNum(ttft['count'])} · '
                    'p95 1ª palavra: ${_fmtNum(ttft['p95'])}s',
                    style: const TextStyle(color: kMuted, fontSize: 11.5),
                  ),
                ),
            ],
            if (_perfStatus.isNotEmpty) ...[
              const SizedBox(height: 8),
              Text(
                _perfStatus,
                style: const TextStyle(color: kMuted, fontSize: 12),
              ),
            ],
          ],
        ),
      ),
    );
  }

  Future<void> _loadUpdateInfo() async {
    final data = await AppUpdater.check();
    if (!mounted) return;
    if (data == null) {
      setState(
        () => _updateInfo = 'Servidor de APK indisponível (porta 8000).',
      );
      return;
    }
    final at = DateTime.tryParse((data['built_at'] ?? '').toString());
    setState(() {
      _updateInfo = at == null
          ? 'APK disponível no servidor.'
          : 'APK disponível: ${at.toLocal()}';
    });
  }

  Future<void> _loadWorlds({bool preferFirst = false}) async {
    if (mounted) setState(() => _loadingWorlds = true);
    try {
      final list = await ApiClient.worlds();
      if (!mounted) return;
      setState(() {
        _worlds = list;
        final current = _worldId;
        final keep = current != null && list.any((w) => w.id == current);
        if (preferFirst || !keep) {
          _worldId = list.isEmpty ? null : list.first.id;
        }
      });
    } catch (e) {
      if (mounted) {
        setState(() {
          _worlds = [];
          _worldId = null;
          _packStatus = e is String ? e : ApiClient.friendly(e);
        });
      }
    } finally {
      if (mounted) setState(() => _loadingWorlds = false);
    }
  }

  String _packFileName(World? world, int worldId) {
    final raw = (world?.name ?? 'mundo').toLowerCase();
    final slug = raw
        .replaceAll(RegExp(r'[^a-z0-9]+'), '-')
        .replaceAll(RegExp(r'^-+|-+$'), '');
    final now = DateTime.now();
    final stamp =
        '${now.year}'
        '${now.month.toString().padLeft(2, '0')}'
        '${now.day.toString().padLeft(2, '0')}-'
        '${now.hour.toString().padLeft(2, '0')}'
        '${now.minute.toString().padLeft(2, '0')}';
    return 'luminus-${slug.isEmpty ? 'mundo-$worldId' : slug}-$stamp.json';
  }

  Future<void> _exportPack() async {
    if (_packBusy) return;
    final wid = _worldId;
    if (wid == null) {
      setState(() => _packStatus = 'Escolha um mundo para exportar.');
      return;
    }
    World? world;
    for (final w in _worlds) {
      if (w.id == wid) {
        world = w;
        break;
      }
    }
    setState(() {
      _packBusy = true;
      _packStatus = 'Preparando o World Pack...';
    });
    try {
      final json = await ApiClient.exportWorldPack(
        wid,
        includeSessions: _includeSessions,
      );
      if (!mounted) return;
      final uri = await LocalFiles.exportJson(
        json,
        suggestedName: _packFileName(world, wid),
      );
      if (!mounted) return;
      setState(() {
        _packStatus = uri == null
            ? 'Exportação cancelada.'
            : 'World Pack salvo (${(json.length / 1024).toStringAsFixed(1)} KB).';
      });
    } catch (e) {
      if (mounted) {
        setState(() => _packStatus = e is String ? e : ApiClient.friendly(e));
      }
    } finally {
      if (mounted) setState(() => _packBusy = false);
    }
  }

  Future<void> _importPack() async {
    if (_packBusy) return;
    setState(() {
      _packBusy = true;
      _packStatus = 'Escolha o arquivo do World Pack...';
    });
    try {
      final text = await LocalFiles.pickJson();
      if (!mounted) return;
      if (text == null) {
        setState(() => _packStatus = 'Importação cancelada.');
        return;
      }
      setState(() => _packStatus = 'Importando mundo...');
      final res = await ApiClient.importWorldPack(text);
      if (!mounted) return;
      final counts =
          (res['imported'] as Map?)?.cast<String, dynamic>() ??
          const <String, dynamic>{};
      setState(() {
        _packStatus =
            'Mundo importado: '
            '${counts['characters'] ?? 0} personagens, '
            '${counts['sessions'] ?? 0} histórias, '
            '${counts['messages'] ?? 0} mensagens.';
      });
      await _loadWorlds(preferFirst: true);
    } catch (e) {
      if (mounted) {
        setState(() => _packStatus = e is String ? e : ApiClient.friendly(e));
      }
    } finally {
      if (mounted) setState(() => _packBusy = false);
    }
  }

  Future<void> _downloadAndInstall() async {
    if (_downloading) return;
    setState(() {
      _downloading = true;
      _progress = 0;
      _updateStatus = 'Baixando APK...';
    });
    try {
      await AppUpdater.downloadAndInstall(
        onProgress: (p) {
          if (mounted) setState(() => _progress = p);
        },
        onStatus: (s) {
          if (mounted) setState(() => _updateStatus = s);
        },
      );
    } catch (e) {
      if (mounted) setState(() => _updateStatus = 'Falhou: $e');
    } finally {
      if (mounted) setState(() => _downloading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return LuminusBackground(
      child: Scaffold(
        backgroundColor: Colors.transparent,
        appBar: AppBar(title: const Text('Ajustes')),
        body: ListView(
          padding: const EdgeInsets.fromLTRB(16, 4, 16, 32),
          children: [
            const SectionHeader(title: 'Perfil'),
            _manaCard(),
            const SizedBox(height: 6),
            const SectionHeader(title: 'Leitura'),
            Card(
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    Row(
                      children: [
                        const Text(
                          'Tamanho do texto',
                          style: TextStyle(
                            fontSize: 15,
                            fontWeight: FontWeight.w600,
                          ),
                        ),
                        const Spacer(),
                        Text(
                          '${(_textScale * 100).round()}%',
                          style: const TextStyle(color: kMuted, fontSize: 12),
                        ),
                      ],
                    ),
                    Slider(
                      value: _textScale,
                      min: .9,
                      max: 1.4,
                      divisions: 10,
                      label: '${(_textScale * 100).round()}%',
                      onChanged: _setTextScale,
                    ),
                    Container(
                      padding: const EdgeInsets.all(12),
                      decoration: BoxDecoration(
                        color: kSurface2,
                        borderRadius: BorderRadius.circular(12),
                        border: Border.all(color: kBorder),
                      ),
                      child: Text(
                        'A cena respira. O mundo lembra.',
                        style: storyStyle(size: 16 * _textScale, height: 1.6),
                      ),
                    ),
                  ],
                ),
              ),
            ),
            const SizedBox(height: 6),
            const SectionHeader(title: 'Modo celular (fallback automático)'),
            Card(
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    Row(
                      children: [
                        Icon(
                          _localMode
                              ? Icons.phone_android
                              : Icons.sync_alt,
                          size: 20,
                          color: _localMode ? kAccent : kPrimary,
                        ),
                        const SizedBox(width: 8),
                        Expanded(
                          child: Text(
                            _localMode
                                ? 'PC offline — servidor local ativo'
                                : 'PC primeiro, celular como reserva',
                            style: const TextStyle(
                              fontSize: 15,
                              fontWeight: FontWeight.w600,
                            ),
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 6),
                    const Text(
                      'Se o PC não responder, o celular roda o motor do '
                      'Luminus e chama a DeepSeek direto. Imagem, vídeo e voz '
                      'do servidor ficam desligados (a voz usa o TTS do '
                      'Android). Quando o PC volta, o progresso é enviado '
                      'para o servidor central automaticamente.',
                      style: TextStyle(
                        color: kMuted,
                        fontSize: 12.5,
                        height: 1.4,
                      ),
                    ),
                    const SizedBox(height: 12),
                    TextField(
                      controller: _deepseekKey,
                      obscureText: true,
                      autocorrect: false,
                      enableSuggestions: false,
                      decoration: const InputDecoration(
                        labelText: 'Chave da DeepSeek',
                        hintText: 'sk-...',
                        prefixIcon: Icon(Icons.key_outlined, size: 20),
                      ),
                    ),
                    const SizedBox(height: 10),
                    TextField(
                      controller: _deepseekModel,
                      decoration: const InputDecoration(
                        labelText: 'Modelo DeepSeek',
                        hintText: 'deepseek-flash',
                        prefixIcon: Icon(Icons.memory_outlined, size: 20),
                      ),
                    ),
                    const SizedBox(height: 10),
                    FilledButton.icon(
                      onPressed: _saveLocalMode,
                      icon: const Icon(Icons.save_outlined, size: 18),
                      label: const Text('Salvar fallback celular'),
                    ),
                    if (_localStatus.isNotEmpty) ...[
                      const SizedBox(height: 10),
                      Text(
                        _localStatus,
                        style: const TextStyle(color: kMuted, fontSize: 12.5),
                      ),
                    ],
                  ],
                ),
              ),
            ),
            const SizedBox(height: 6),
            const SectionHeader(title: 'Conexão'),
            Card(
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    const Text(
                      'Servidor do PC',
                      style: TextStyle(
                        fontSize: 15,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                    const SizedBox(height: 4),
                    const Text(
                      'Wi-Fi local ou Tailscale. O app tenta os dois automaticamente.',
                      style: TextStyle(
                        color: kMuted,
                        fontSize: 12.5,
                        height: 1.4,
                      ),
                    ),
                    const SizedBox(height: 14),
                    TextField(
                      controller: _url,
                      keyboardType: TextInputType.url,
                      decoration: const InputDecoration(
                        hintText: ApiClient.defaultServer,
                        prefixIcon: Icon(Icons.dns_outlined, size: 20),
                      ),
                    ),
                    const SizedBox(height: 12),
                    Row(
                      children: [
                        Expanded(
                          child: FilledButton(
                            onPressed: _save,
                            child: const Text('Salvar'),
                          ),
                        ),
                        const SizedBox(width: 10),
                        Expanded(
                          child: OutlinedButton(
                            onPressed: _test,
                            child: const Text('Testar'),
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 10),
                    OutlinedButton.icon(
                      onPressed: _discover,
                      icon: const Icon(Icons.wifi_find, size: 20),
                      label: const Text('Descobrir automaticamente'),
                    ),
                    if (_status.isNotEmpty) ...[
                      const SizedBox(height: 14),
                      Text(
                        _status,
                        style: const TextStyle(
                          color: kMuted,
                          fontSize: 12.5,
                          height: 1.4,
                        ),
                      ),
                    ],
                  ],
                ),
              ),
            ),
            if (MobileMode.supported) ...[
              const SectionHeader(title: 'Sincronizar com o PC'),
              Card(
                child: Padding(
                  padding: const EdgeInsets.all(16),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      const Text(
                        'Puxar do PC',
                        style: TextStyle(
                          fontSize: 15,
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                      const SizedBox(height: 4),
                      const Text(
                        'Traz mundos, histórias, personagens, sessões e as '
                        'imagens deles para o celular. Enviar ao PC leva o '
                        'progresso feito aqui; se a mesma sessão avançou nos '
                        'dois lados, o PC preserva as duas versões criando '
                        'uma ramificação.',
                        style: TextStyle(
                          color: kMuted,
                          fontSize: 12.5,
                          height: 1.4,
                        ),
                      ),
                      const SizedBox(height: 12),
                      Row(
                        children: [
                          Expanded(
                            child: OutlinedButton.icon(
                              onPressed: _syncBusy ? null : _syncPull,
                              icon: const Icon(Icons.download_outlined, size: 18),
                              label: const Text('Puxar do PC'),
                            ),
                          ),
                          const SizedBox(width: 10),
                          Expanded(
                            child: FilledButton.icon(
                              onPressed: _syncBusy ? null : _syncPush,
                              icon: const Icon(Icons.upload_outlined, size: 18),
                              label: const Text('Enviar ao PC'),
                            ),
                          ),
                        ],
                      ),
                      if (_syncBusy) ...[
                        const SizedBox(height: 10),
                        const LinearProgressIndicator(minHeight: 3),
                      ],
                      if (_syncStatus.isNotEmpty) ...[
                        const SizedBox(height: 10),
                        Text(
                          _syncStatus,
                          style: const TextStyle(
                            color: kMuted,
                            fontSize: 12.5,
                            height: 1.4,
                          ),
                        ),
                      ],
                    ],
                  ),
                ),
              ),
            ],
            const SectionHeader(title: 'Mundos e World Packs'),
            Card(
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    const Text(
                      'Exportar / importar mundo',
                      style: TextStyle(
                        fontSize: 15,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                    const SizedBox(height: 4),
                    const Text(
                      'O pack leva mundo, elenco, lore e, se quiser, '
                      'as histórias com mensagens, capítulos e memória.',
                      style: TextStyle(
                        color: kMuted,
                        fontSize: 12.5,
                        height: 1.4,
                      ),
                    ),
                    const SizedBox(height: 14),
                    if (_loadingWorlds)
                      const LinearProgressIndicator(minHeight: 4)
                    else if (_worlds.isEmpty)
                      const Text(
                        'Nenhum mundo cadastrado ainda.',
                        style: TextStyle(color: kMuted, fontSize: 12.5),
                      )
                    else
                      DropdownButtonFormField<int>(
                        key: ValueKey('pack-world-$_worldId'),
                        initialValue: _worldId,
                        isExpanded: true,
                        decoration: const InputDecoration(
                          labelText: 'Mundo',
                          border: OutlineInputBorder(),
                        ),
                        items: _worlds
                            .map(
                              (w) => DropdownMenuItem(
                                value: w.id,
                                child: Text(
                                  w.name,
                                  overflow: TextOverflow.ellipsis,
                                ),
                              ),
                            )
                            .toList(),
                        onChanged: _packBusy
                            ? null
                            : (v) => setState(() => _worldId = v),
                      ),
                    const SizedBox(height: 10),
                    SwitchListTile(
                      contentPadding: EdgeInsets.zero,
                      value: _includeSessions,
                      onChanged: _packBusy
                          ? null
                          : (v) => setState(() => _includeSessions = v),
                      title: const Text(
                        'Incluir histórias',
                        style: TextStyle(
                          fontSize: 14,
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                      subtitle: const Text(
                        'Mensagens, capítulos, elenco e memória de cada save.',
                        style: TextStyle(
                          fontSize: 11.5,
                          color: kMuted,
                          height: 1.4,
                        ),
                      ),
                    ),
                    const SizedBox(height: 6),
                    Row(
                      children: [
                        Expanded(
                          child: FilledButton.icon(
                            onPressed: _packBusy || _worldId == null
                                ? null
                                : _exportPack,
                            icon: const Icon(
                              Icons.upload_file_outlined,
                              size: 18,
                            ),
                            label: const Text('Exportar'),
                          ),
                        ),
                        const SizedBox(width: 10),
                        Expanded(
                          child: OutlinedButton.icon(
                            onPressed: _packBusy ? null : _importPack,
                            icon: const Icon(Icons.download_outlined, size: 18),
                            label: const Text('Importar'),
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 10),
                    OutlinedButton.icon(
                      onPressed: () => Navigator.push(
                        context,
                        MaterialPageRoute(
                          builder: (_) =>
                              PlacesScreen(initialWorldId: _worldId),
                        ),
                      ),
                      icon: const Icon(Icons.place_outlined, size: 18),
                      label: const Text('Criar ambientes próprios'),
                    ),
                    if (_packBusy) ...[
                      const SizedBox(height: 10),
                      const LinearProgressIndicator(minHeight: 4),
                    ],
                    if (_packStatus.isNotEmpty) ...[
                      const SizedBox(height: 10),
                      Text(
                        _packStatus,
                        style: const TextStyle(
                          color: kMuted,
                          fontSize: 12,
                          height: 1.4,
                        ),
                      ),
                    ],
                    const SizedBox(height: 6),
                    const Text(
                      'A importação cria um mundo novo; nunca sobrescreve o original.',
                      style: TextStyle(
                        color: kMuted,
                        fontSize: 11,
                        height: 1.4,
                      ),
                    ),
                  ],
                ),
              ),
            ),
            const SectionHeader(title: 'Atualizações'),
            Card(
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    const Text(
                      'App no celular',
                      style: TextStyle(
                        fontSize: 15,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                    const SizedBox(height: 4),
                    Text(
                      _updateInfo,
                      style: const TextStyle(
                        color: kMuted,
                        fontSize: 12.5,
                        height: 1.4,
                      ),
                    ),
                    const SizedBox(height: 12),
                    if (_downloading) ...[
                      ClipRRect(
                        borderRadius: BorderRadius.circular(8),
                        child: LinearProgressIndicator(
                          value: _progress > 0 ? _progress : null,
                          minHeight: 8,
                        ),
                      ),
                      const SizedBox(height: 6),
                      Text(
                        '${(_progress * 100).toStringAsFixed(0)}%',
                        textAlign: TextAlign.center,
                        style: const TextStyle(color: kMuted, fontSize: 11.5),
                      ),
                      const SizedBox(height: 10),
                    ],
                    FilledButton.icon(
                      onPressed: _downloading ? null : _downloadAndInstall,
                      icon: const Icon(Icons.system_update_alt, size: 20),
                      label: Text(
                        _downloading
                            ? 'Baixando...'
                            : 'Baixar e instalar atualização',
                      ),
                    ),
                    const SizedBox(height: 8),
                    TextButton.icon(
                      onPressed: _downloading ? null : _loadUpdateInfo,
                      icon: const Icon(Icons.refresh, size: 18),
                      label: const Text('Verificar de novo'),
                    ),
                    const SizedBox(height: 4),
                    const Text(
                      'O Android vai pedir para permitir a instalação de apps desconhecidos para o Luminus. '
                      'A atualização preserva o endereço do servidor salvo.',
                      style: TextStyle(
                        color: kMuted,
                        fontSize: 11,
                        height: 1.4,
                      ),
                    ),
                    if (_updateStatus.isNotEmpty) ...[
                      const SizedBox(height: 10),
                      Text(
                        _updateStatus,
                        style: const TextStyle(
                          color: kMuted,
                          fontSize: 12,
                          height: 1.4,
                        ),
                      ),
                    ],
                  ],
                ),
              ),
            ),
            const SectionHeader(title: 'Desempenho'),
            _perfCard(),
            const SizedBox(height: 6),
            const SectionHeader(title: 'Administração'),
            Card(
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    const Text(
                      'Chave de administrador',
                      style: TextStyle(
                        fontSize: 15,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                    const SizedBox(height: 4),
                    const Text(
                      'Use a mesma LUMINUS_ADMIN_KEY definida em '
                      'server/.env. Com LUMINUS_REQUIRE_ADMIN_KEY=1, todas '
                      'as ações do app enviam esta chave.',
                      style: TextStyle(
                        color: kMuted,
                        fontSize: 12.5,
                        height: 1.4,
                      ),
                    ),
                    const SizedBox(height: 12),
                    TextField(
                      controller: _adminKey,
                      obscureText: true,
                      autocorrect: false,
                      enableSuggestions: false,
                      decoration: const InputDecoration(
                        hintText: 'Chave de administrador',
                        prefixIcon: Icon(Icons.key_outlined, size: 20),
                      ),
                    ),
                    const SizedBox(height: 10),
                    FilledButton.icon(
                      onPressed: _saveAdminKey,
                      icon: const Icon(Icons.lock_outline, size: 18),
                      label: const Text('Salvar chave'),
                    ),
                    if (_adminStatus.isNotEmpty) ...[
                      const SizedBox(height: 10),
                      Text(
                        _adminStatus,
                        style: const TextStyle(color: kMuted, fontSize: 12.5),
                      ),
                    ],
                  ],
                ),
              ),
            ),
            const SectionHeader(title: 'Sobre'),
            Card(
              child: Column(
                children: [
                  ListTile(
                    leading: const Icon(Icons.auto_stories, color: kPrimary),
                    title: const Text('Luminus'),
                    subtitle: const Text('RPG narrado por IA local'),
                  ),
                  const Divider(height: 1),
                  ListTile(
                    leading: const Icon(Icons.bolt_outlined, color: kAccent),
                    title: const Text('Servidor atual'),
                    subtitle: Text(
                      ApiClient.baseUrl,
                      style: const TextStyle(color: kMuted, fontSize: 12),
                    ),
                  ),
                  const Divider(height: 1),
                  ListTile(
                    leading: const Icon(Icons.auto_awesome, color: kPrimary),
                    title: const Text('Capas com IA'),
                    subtitle: const Text(
                      'DeepSeek cria o prompt; o servidor renderiza a imagem.',
                      style: TextStyle(color: kMuted, fontSize: 12),
                    ),
                  ),
                ],
              ),
            ),
            const SizedBox(height: 18),
            const Center(
              child: Text(
                'Ícones: game-icons.net (CC BY 3.0) · Molduras: Kenney (CC0)',
                textAlign: TextAlign.center,
                style: TextStyle(color: kMuted, fontSize: 10.5),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
