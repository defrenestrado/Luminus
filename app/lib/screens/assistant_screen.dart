import 'dart:math' as math;
import 'dart:typed_data';

import 'package:audioplayers/audioplayers.dart';
import 'package:flutter/material.dart';

import '../api.dart';
import '../theme.dart';

class LuxileProposal {
  final String id;
  final String tool;
  final Map<String, dynamic> args;
  final String title;
  final String subtitle;
  final List<String> details;
  final String image;
  bool applied = false;
  bool applying = false;
  bool discarded = false;

  LuxileProposal({
    required this.id,
    required this.tool,
    required this.args,
    required this.title,
    required this.subtitle,
    required this.details,
    required this.image,
  });

  factory LuxileProposal.fromJson(Map<String, dynamic> j) => LuxileProposal(
    id: (j['id'] ?? '').toString(),
    tool: (j['tool'] ?? '').toString(),
    args: ((j['args'] as Map?) ?? const {}).cast<String, dynamic>(),
    title: (j['title'] ?? 'Alteração proposta').toString(),
    subtitle: (j['subtitle'] ?? '').toString(),
    details: ((j['details'] as List?) ?? const [])
        .map((e) => e.toString())
        .toList(),
    image: (j['image'] ?? '').toString(),
  );
}

class _LuxMsg {
  final String role;
  String text;
  final List<LuxileProposal> proposals;
  _LuxMsg(this.role, this.text, {this.proposals = const []});
}

class AssistantScreen extends StatefulWidget {
  final String? contextType;
  final int? contextId;
  final String? contextLabel;

  const AssistantScreen({
    super.key,
    this.contextType,
    this.contextId,
    this.contextLabel,
  });

  @override
  State<AssistantScreen> createState() => _AssistantScreenState();
}

/// Abre a Luxile já focada em um NPC, história ou sessão específica.
Future<void> openLuxile(
  BuildContext context, {
  String? contextType,
  int? contextId,
  String? contextLabel,
}) {
  return Navigator.of(context).push(
    MaterialPageRoute(
      builder: (_) => AssistantScreen(
        contextType: contextType,
        contextId: contextId,
        contextLabel: contextLabel,
      ),
    ),
  );
}

class _AssistantScreenState extends State<AssistantScreen>
    with SingleTickerProviderStateMixin {
  final _input = TextEditingController();
  final _scroll = ScrollController();
  final _player = AudioPlayer();
  late final AnimationController _pulse;
  final List<_LuxMsg> _msgs = [];
  List<Character> _characters = [];
  bool _loading = false;
  bool _loadingChars = true;
  bool _voiceOn = true;
  bool _speaking = false;
  int? _chatId;
  String? _focusName;
  String? _focusType;
  int? _focusId;
  double _lastKeyboardInset = 0;

  static String _typeLabel(String? type) {
    switch (type) {
      case 'story':
        return 'história';
      case 'session':
        return 'sessão';
      case 'character':
        return 'personagem';
      default:
        return 'item';
    }
  }

  static String _focusGreeting(String type, String name) {
    if (type == 'story') {
      return 'Estou com a história "$name" em foco. Pode me perguntar qualquer '
          'coisa sobre ela — enredo, elenco, ganchos, furos ou melhorias — ou '
          'pedir para trazer um personagem do KAGESEKAI para ela.';
    }
    if (type == 'session') {
      return 'Estou com a sessão "$name" em foco. Pode perguntar sobre a '
          'história que está jogando, continuidade, elenco, cenas ou correções.';
    }
    return 'Estou com "$name" em foco. Pode me perguntar qualquer coisa sobre '
        'esse personagem — ficha, voz, segredos, relações ou melhorias.';
  }

  static const _quick = [
    (
      'Criar NPC',
      Icons.auto_awesome,
      Color(0xFF22D3EE),
      'Quero criar um NPC novo. Me guie com perguntas curtas e proponha a ficha completa.',
    ),
    (
      'Melhorias',
      Icons.insights,
      Color(0xFFF0ABFC),
      'Analise minhas histórias e personagens e sugira melhorias concretas para o que mais precisa.',
    ),
    (
      'História',
      Icons.menu_book,
      Color(0xFFA855F7),
      'Quero trabalhar em uma história/narrativa. Veja as histórias existentes e sugira melhorias ou uma nova.',
    ),
    (
      'Corrigir',
      Icons.healing,
      Color(0xFFF59E0B),
      'Revise as últimas sessões e sugira correções de continuidade e coerência.',
    ),
    (
      'Kagesekai',
      Icons.swap_horiz_rounded,
      Color(0xFF34D399),
      'Quero trazer um personagem do KAGESEKAI para a história que estou jogando. '
          'Liste meus personagens do KAGESEKAI, pergunte se ele entra como NPC '
          'narrativo ou como jogador (protagonista) e proponha a conversão para o '
          'mundo da história atual.',
    ),
  ];

  @override
  void initState() {
    super.initState();
    _pulse = AnimationController(
      vsync: this,
      duration: const Duration(seconds: 2),
    )..repeat(reverse: true);
    final initialType = widget.contextType;
    final initialId = widget.contextId;
    if (initialType != null &&
        initialType.isNotEmpty &&
        initialId != null) {
      _focusType = initialType;
      _focusId = initialId;
      final label = (widget.contextLabel ?? '').trim();
      _focusName = label.isNotEmpty
          ? label
          : '${_typeLabel(initialType)} #$initialId';
      _msgs.add(
        _LuxMsg('luxile', _focusGreeting(initialType, _focusName!)),
      );
    } else {
      _msgs.add(
        _LuxMsg(
          'luxile',
          'Oi! Eu sou a Luxile, sua kenomimi cyber de criação. '
          'Posso criar NPCs, melhorar histórias e trazer personagens do KAGESEKAI '
          'para a história que você está jogando. '
          'Quando eu propor algo, aparece um cartão com Aplicar/Descartar.',
        ),
      );
    }
    _loadCharacters();
  }

  Future<void> _loadCharacters() async {
    try {
      final list = await ApiClient.characters();
      if (!mounted) return;
      setState(() {
        _characters = list.where((c) => c.kind == 'npc').take(14).toList();
        _loadingChars = false;
      });
    } catch (_) {
      if (mounted) setState(() => _loadingChars = false);
    }
  }

  @override
  void dispose() {
    _pulse.dispose();
    _input.dispose();
    _scroll.dispose();
    _player.dispose();
    super.dispose();
  }

  void _scrollDown() {
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!_scroll.hasClients) return;
      _scroll.animateTo(
        _scroll.position.maxScrollExtent + 120,
        duration: const Duration(milliseconds: 280),
        curve: Curves.easeOut,
      );
    });
  }

  Future<void> _send([String? preset]) async {
    if (_loading) return;
    final text = (preset ?? _input.text).trim();
    if (text.isEmpty) return;
    _input.clear();
    setState(() {
      _msgs.add(_LuxMsg('user', text));
      _loading = true;
    });
    _scrollDown();
    try {
      final data = await ApiClient.assistantChat(
        message: text,
        chatId: _chatId,
        contextType: _focusId != null ? (_focusType ?? 'character') : '',
        contextId: _focusId,
      );
      _chatId = (data['chat_id'] as num?)?.toInt() ?? _chatId;
      final reply = (data['reply'] ?? 'Pronto.').toString();
      final props = ((data['proposals'] as List?) ?? const [])
          .map((e) => LuxileProposal.fromJson((e as Map).cast<String, dynamic>()))
          .toList();
      if (!mounted) return;
      setState(() {
        _msgs.add(_LuxMsg('luxile', reply, proposals: props));
        _loading = false;
      });
      _scrollDown();
      if (_voiceOn && reply.trim().isNotEmpty) {
        _speak(reply);
      }
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _msgs.add(_LuxMsg('luxile', 'Ops: $e'));
        _loading = false;
      });
      _scrollDown();
    }
  }

  Future<void> _speak(String text) async {
    if (_speaking) return;
    final clean = text
        .replaceAll(RegExp(r'[*_#`>]'), '')
        .replaceAll(RegExp(r'\s+'), ' ')
        .trim();
    if (clean.isEmpty) return;
    setState(() => _speaking = true);
    try {
      final Uint8List bytes = await ApiClient.tts(
        clean.length > 900 ? clean.substring(0, 900) : clean,
      );
      await _player.stop();
      await _player.play(BytesSource(bytes, mimeType: 'audio/wav'));
    } catch (_) {
      // voz e opcional; silencia falhas
    } finally {
      if (mounted) setState(() => _speaking = false);
    }
  }

  Future<void> _apply(LuxileProposal p) async {
    if (p.applying || p.applied || p.discarded) return;
    setState(() => p.applying = true);
    try {
      final res = await ApiClient.assistantApply([
        {'tool': p.tool, 'args': p.args},
      ]);
      final results = (res['results'] as List?) ?? const [];
      final first = results.isNotEmpty
          ? (results.first as Map).cast<String, dynamic>()
          : <String, dynamic>{};
      if (first['ok'] != true) {
        throw (first['error'] ?? 'não foi possível aplicar').toString();
      }
      if (!mounted) return;
      setState(() {
        p.applying = false;
        p.applied = true;
      });
      _snack('Aplicado: ${p.title}');
      _loadCharacters();
    } catch (e) {
      if (!mounted) return;
      setState(() => p.applying = false);
      _snack('Erro ao aplicar: $e');
    }
  }

  void _snack(String text) {
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(content: Text(text), duration: const Duration(seconds: 3)),
    );
  }

  void _newChat() {
    _player.stop();
    setState(() {
      _chatId = null;
      _focusType = null;
      _focusId = null;
      _focusName = null;
      _msgs
        ..clear()
        ..add(
          _LuxMsg(
            'luxile',
            'Nova conversa! O que vamos criar ou melhorar agora?',
          ),
        );
    });
  }

  void _focusCharacter(Character c) {
    if (_focusType == 'character' && _focusId == c.id) {
      setState(() {
        _focusType = null;
        _focusId = null;
        _focusName = null;
      });
      return;
    }
    setState(() {
      _focusType = 'character';
      _focusId = c.id;
      _focusName = c.name;
    });
    _send('Analise ${c.name} (id ${c.id}) e sugira melhorias concretas.');
  }

  double _rawKeyboardInset(BuildContext context) {
    final view = View.maybeOf(context);
    if (view == null) return MediaQuery.viewInsetsOf(context).bottom;
    return MediaQueryData.fromView(view).viewInsets.bottom;
  }

  @override
  Widget build(BuildContext context) {
    final kbInset = _rawKeyboardInset(context);
    final compact = kbInset > 80;
    if (kbInset != _lastKeyboardInset) {
      _lastKeyboardInset = kbInset;
      if (compact) {
        WidgetsBinding.instance.addPostFrameCallback((_) {
          if (_scroll.hasClients) {
            _scroll.animateTo(
              _scroll.position.maxScrollExtent + 120,
              duration: const Duration(milliseconds: 200),
              curve: Curves.easeOut,
            );
          }
        });
      }
    }
    return Scaffold(
      backgroundColor: kBg,
      resizeToAvoidBottomInset: true,
      body: SafeArea(
        bottom: false,
        child: Column(
          children: [
            _header(compact: compact),
            if (!compact && !_loadingChars && _characters.isNotEmpty)
              _focusStrip(),
            if (!compact &&
                _focusType != null &&
                _focusType != 'character')
              _contextBanner(),
            Expanded(child: _messages(hideHero: compact)),
            if (_loading) _thinkingBubble(),
            if (!compact && _focusName != null) _focusBar(),
            _composer(),
          ],
        ),
      ),
    );
  }

  Widget _header({bool compact = false}) {
    return Container(
      margin: compact
          ? const EdgeInsets.fromLTRB(14, 6, 14, 4)
          : const EdgeInsets.fromLTRB(14, 10, 14, 8),
      padding: EdgeInsets.all(compact ? 8 : 14),
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(24),
        border: Border.all(color: kPrimary.withValues(alpha: .45)),
        gradient: LinearGradient(
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
          colors: [
            kPrimaryDeep.withValues(alpha: .55),
            kSurface,
            const Color(0xFF102A3A),
          ],
        ),
      ),
      child: Column(
        children: [
          Row(
            children: [
              if (Navigator.of(context).canPop())
                IconButton(
                  tooltip: 'Voltar',
                  visualDensity: VisualDensity.compact,
                  onPressed: () => Navigator.of(context).pop(),
                  icon: const Icon(Icons.arrow_back_rounded, color: kText),
                ),
              _LuxileMascot(size: compact ? 40 : 62, pulse: _pulse),
              SizedBox(width: compact ? 9 : 12),
              const Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      'Luxile',
                      style: TextStyle(
                        fontSize: 21,
                        fontWeight: FontWeight.w800,
                        color: kText,
                        letterSpacing: .2,
                      ),
                    ),
                    SizedBox(height: 2),
                    Text(
                      'Assistente criativa • kenomimi cyber',
                      style: TextStyle(fontSize: 12, color: kAccent),
                    ),
                  ],
                ),
              ),
              IconButton(
                tooltip: _voiceOn ? 'Voz ligada' : 'Voz desligada',
                onPressed: () => setState(() => _voiceOn = !_voiceOn),
                visualDensity: compact ? VisualDensity.compact : null,
                icon: Icon(
                  _voiceOn ? Icons.volume_up_rounded : Icons.volume_off_rounded,
                  color: _voiceOn ? const Color(0xFF22D3EE) : kMuted,
                ),
              ),
              IconButton(
                tooltip: 'Nova conversa',
                onPressed: _newChat,
                visualDensity: compact ? VisualDensity.compact : null,
                icon: const Icon(Icons.add_comment_outlined, color: kMuted),
              ),
            ],
          ),
          if (!compact) ...[
            const SizedBox(height: 12),
            GridView.count(
              crossAxisCount: 2,
              shrinkWrap: true,
              physics: const NeverScrollableScrollPhysics(),
              mainAxisSpacing: 8,
              crossAxisSpacing: 8,
              childAspectRatio: 3.4,
              children: [
                for (final q in _quick)
                  _QuickTile(
                    label: q.$1,
                    icon: q.$2,
                    color: q.$3,
                    onTap: () {
                      if (q.$1 != 'Criar NPC') {
                        setState(() {
                          _focusId = null;
                          _focusName = null;
                        });
                      }
                      _send(q.$4);
                    },
                  ),
              ],
            ),
          ],
        ],
      ),
    );
  }

  Widget _contextBanner() {
    final isStory = _focusType == 'story';
    return Padding(
      padding: const EdgeInsets.fromLTRB(14, 4, 14, 6),
      child: Container(
        padding: const EdgeInsets.fromLTRB(12, 8, 6, 8),
        decoration: BoxDecoration(
          color: kPrimaryDeep.withValues(alpha: .28),
          borderRadius: BorderRadius.circular(14),
          border: Border.all(color: kPrimary.withValues(alpha: .5)),
        ),
        child: Row(
          children: [
            Icon(
              isStory ? Icons.menu_book_outlined : Icons.forum_outlined,
              size: 17,
              color: kAccent,
            ),
            const SizedBox(width: 8),
            Expanded(
              child: Text(
                'Conversando sobre ${_typeLabel(_focusType)}: ${_focusName ?? ''}',
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: const TextStyle(
                  fontSize: 12,
                  fontWeight: FontWeight.w600,
                  color: kText,
                ),
              ),
            ),
            IconButton(
              tooltip: 'Sair do foco',
              visualDensity: VisualDensity.compact,
              onPressed: () => setState(() {
                _focusType = null;
                _focusId = null;
                _focusName = null;
              }),
              icon: const Icon(Icons.close, size: 17, color: kMuted),
            ),
          ],
        ),
      ),
    );
  }

  Widget _focusStrip() {
    return SizedBox(
      height: 78,
      child: ListView.separated(
        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 4),
        scrollDirection: Axis.horizontal,
        itemCount: _characters.length,
        separatorBuilder: (_, _) => const SizedBox(width: 8),
        itemBuilder: (context, i) {
          final c = _characters[i];
          final selected = _focusType == 'character' && _focusId == c.id;
          final img = c.portraits['neutral'] ?? c.avatar;
          return GestureDetector(
            onTap: () => _focusCharacter(c),
            child: Container(
              width: 68,
              padding: const EdgeInsets.symmetric(horizontal: 4, vertical: 5),
              decoration: BoxDecoration(
                color: selected
                    ? kPrimary.withValues(alpha: .28)
                    : kSurface,
                borderRadius: BorderRadius.circular(16),
                border: Border.all(
                  color: selected ? const Color(0xFF22D3EE) : kBorder,
                  width: selected ? 1.6 : 1,
                ),
              ),
              child: Column(
                children: [
                  _charAvatar(img, c.name, 38),
                  const SizedBox(height: 4),
                  Text(
                    c.name.split(' ').first,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: TextStyle(
                      fontSize: 10.5,
                      color: selected ? kText : kMuted,
                      fontWeight: selected ? FontWeight.w700 : FontWeight.w500,
                    ),
                  ),
                ],
              ),
            ),
          );
        },
      ),
    );
  }

  Widget _charAvatar(String img, String name, double size) {
    if (img.trim().isEmpty) {
      return Container(
        width: size,
        height: size,
        decoration: BoxDecoration(
          color: kPrimaryDeep.withValues(alpha: .5),
          shape: BoxShape.circle,
        ),
        alignment: Alignment.center,
        child: Text(
          name.isNotEmpty ? name[0].toUpperCase() : '?',
          style: const TextStyle(
            color: kText,
            fontWeight: FontWeight.w800,
            fontSize: 15,
          ),
        ),
      );
    }
    return ClipOval(
      child: Image.network(
        ApiClient.mediaUrl(img),
        width: size,
        height: size,
        fit: BoxFit.cover,
        errorBuilder: (_, _, _) => Container(
          width: size,
          height: size,
          color: kSurface2,
          alignment: Alignment.center,
          child: const Icon(Icons.person, color: kMuted, size: 18),
        ),
      ),
    );
  }

  Widget _messages({bool hideHero = false}) {
    return Column(
      children: [
        if (!hideHero && _msgs.length == 1) _welcomeHero(),
        Expanded(
          child: ListView.builder(
            controller: _scroll,
            padding: const EdgeInsets.fromLTRB(14, 6, 14, 14),
            itemCount: _msgs.length,
            itemBuilder: (context, index) => _messageTile(_msgs[index]),
          ),
        ),
      ],
    );
  }

  Widget _welcomeHero() {
    return Container(
      margin: const EdgeInsets.fromLTRB(14, 4, 14, 6),
      height: 148,
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(20),
        border: Border.all(color: const Color(0xFF22D3EE).withValues(alpha: .45)),
        gradient: LinearGradient(
          colors: [
            const Color(0xFF12263A),
            kSurface,
          ],
        ),
      ),
      clipBehavior: Clip.antiAlias,
      child: Row(
        children: [
          SizedBox(
            width: 112,
            height: 148,
            child: Image.asset(
              'assets/images/ui/luxile_full.png',
              fit: BoxFit.cover,
              alignment: Alignment.topCenter,
            ),
          ),
          Expanded(
            child: Padding(
              padding: const EdgeInsets.all(12),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                mainAxisAlignment: MainAxisAlignment.center,
                children: const [
                  Text(
                    'Luxile',
                    style: TextStyle(
                      color: kText,
                      fontSize: 16,
                      fontWeight: FontWeight.w800,
                    ),
                  ),
                  SizedBox(height: 4),
                  Text(
                    'Sua kenomimi cyber de criação: monta NPCs, revisa histórias e propõe melhorias com cartões de Aplicar/Descartar.',
                    style: TextStyle(
                      color: kMuted,
                      fontSize: 12,
                      height: 1.35,
                    ),
                  ),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }

  Widget _messageTile(_LuxMsg m) {
    if (m.role == 'user') {
      return Align(
        alignment: Alignment.centerRight,
        child: Container(
          margin: const EdgeInsets.only(top: 10, left: 40),
          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
          decoration: BoxDecoration(
            gradient: const LinearGradient(
              colors: [kPrimaryDeep, kPrimary],
            ),
            borderRadius: BorderRadius.circular(18),
          ),
          child: Text(
            m.text,
            style: const TextStyle(color: Colors.white, fontSize: 14, height: 1.35),
          ),
        ),
      );
    }
    return Padding(
      padding: const EdgeInsets.only(top: 12),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Padding(
            padding: const EdgeInsets.only(top: 2),
            child: _LuxileMascot(size: 30, pulse: _pulse, compact: true),
          ),
          const SizedBox(width: 8),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Container(
                  padding: const EdgeInsets.fromLTRB(13, 10, 8, 10),
                  decoration: BoxDecoration(
                    color: kSurface,
                    borderRadius: BorderRadius.circular(18),
                    border: Border.all(color: kBorder),
                  ),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        m.text,
                        style: const TextStyle(
                          color: kText,
                          fontSize: 14,
                          height: 1.4,
                        ),
                      ),
                      const SizedBox(height: 4),
                      Row(
                        mainAxisAlignment: MainAxisAlignment.end,
                        children: [
                          InkWell(
                            onTap: () => _speak(m.text),
                            borderRadius: BorderRadius.circular(20),
                            child: const Padding(
                              padding: EdgeInsets.all(4),
                              child: Icon(
                                Icons.record_voice_over_rounded,
                                size: 16,
                                color: kAccent,
                              ),
                            ),
                          ),
                        ],
                      ),
                    ],
                  ),
                ),
                for (final p in m.proposals) _proposalCard(p),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _proposalCard(LuxileProposal p) {
    return Container(
      margin: const EdgeInsets.only(top: 8),
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(18),
        border: Border.all(
          color: p.applied
              ? const Color(0xFF34D399).withValues(alpha: .7)
              : p.discarded
              ? kBorder
              : const Color(0xFF22D3EE).withValues(alpha: .55),
        ),
        gradient: LinearGradient(
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
          colors: [
            const Color(0xFF12263A).withValues(alpha: .85),
            kSurface2,
          ],
        ),
      ),
      child: Opacity(
        opacity: p.discarded ? .45 : 1,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                _proposalThumb(p.image),
                const SizedBox(width: 10),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        p.title,
                        style: const TextStyle(
                          color: kText,
                          fontWeight: FontWeight.w800,
                          fontSize: 14,
                        ),
                      ),
                      if (p.subtitle.isNotEmpty)
                        Padding(
                          padding: const EdgeInsets.only(top: 2),
                          child: Text(
                            p.subtitle,
                            style: const TextStyle(color: kMuted, fontSize: 11.5),
                          ),
                        ),
                    ],
                  ),
                ),
                if (p.applied)
                  const Icon(Icons.verified_rounded, color: Color(0xFF34D399)),
              ],
            ),
            if (p.details.isNotEmpty) ...[
              const SizedBox(height: 8),
              for (final d in p.details)
                Padding(
                  padding: const EdgeInsets.only(bottom: 3),
                  child: Row(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      const Padding(
                        padding: EdgeInsets.only(top: 4),
                        child: Icon(Icons.circle, size: 5, color: kAccent),
                      ),
                      const SizedBox(width: 7),
                      Expanded(
                        child: Text(
                          d,
                          style: const TextStyle(
                            color: kText,
                            fontSize: 12.5,
                            height: 1.35,
                          ),
                        ),
                      ),
                    ],
                  ),
                ),
            ],
            const SizedBox(height: 8),
            if (p.applied)
              const Text(
                'Aplicado ✓',
                style: TextStyle(
                  color: Color(0xFF34D399),
                  fontWeight: FontWeight.w700,
                  fontSize: 12.5,
                ),
              )
            else if (p.discarded)
              const Text(
                'Descartado',
                style: TextStyle(color: kMuted, fontSize: 12),
              )
            else
              Row(
                children: [
                  FilledButton.icon(
                    onPressed: p.applying ? null : () => _apply(p),
                    icon: p.applying
                        ? const SizedBox(
                            width: 14,
                            height: 14,
                            child: CircularProgressIndicator(
                              strokeWidth: 2,
                              color: Colors.white,
                            ),
                          )
                        : const Icon(Icons.check_rounded, size: 17),
                    label: const Text('Aplicar'),
                    style: FilledButton.styleFrom(
                      padding: const EdgeInsets.symmetric(
                        horizontal: 14,
                        vertical: 9,
                      ),
                      textStyle: const TextStyle(
                        fontSize: 13,
                        fontWeight: FontWeight.w700,
                      ),
                    ),
                  ),
                  const SizedBox(width: 8),
                  OutlinedButton(
                    onPressed: p.applying
                        ? null
                        : () => setState(() => p.discarded = true),
                    style: OutlinedButton.styleFrom(
                      foregroundColor: kMuted,
                      side: const BorderSide(color: kBorder),
                      padding: const EdgeInsets.symmetric(
                        horizontal: 14,
                        vertical: 9,
                      ),
                      shape: RoundedRectangleBorder(
                        borderRadius: BorderRadius.circular(14),
                      ),
                    ),
                    child: const Text('Descartar', style: TextStyle(fontSize: 13)),
                  ),
                ],
              ),
          ],
        ),
      ),
    );
  }

  Widget _proposalThumb(String image) {
    if (image.trim().isNotEmpty) {
      return ClipRRect(
        borderRadius: BorderRadius.circular(12),
        child: Image.network(
          ApiClient.mediaUrl(image),
          width: 52,
          height: 52,
          fit: BoxFit.cover,
          errorBuilder: (_, _, _) => _thumbFallback(),
        ),
      );
    }
    return _thumbFallback();
  }

  Widget _thumbFallback() {
    return Container(
      width: 52,
      height: 52,
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(12),
        color: const Color(0xFF22D3EE).withValues(alpha: .16),
        border: Border.all(color: const Color(0xFF22D3EE).withValues(alpha: .5)),
      ),
      child: const Icon(Icons.auto_awesome, color: Color(0xFF22D3EE)),
    );
  }

  Widget _thinkingBubble() {
    return Padding(
      padding: const EdgeInsets.fromLTRB(14, 2, 14, 8),
      child: Row(
        children: [
          _LuxileMascot(size: 30, pulse: _pulse, compact: true),
          const SizedBox(width: 8),
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
            decoration: BoxDecoration(
              color: kSurface,
              borderRadius: BorderRadius.circular(18),
              border: Border.all(color: kBorder),
            ),
            child: Row(
              children: const [
                SizedBox(
                  width: 14,
                  height: 14,
                  child: CircularProgressIndicator(
                    strokeWidth: 2,
                    color: Color(0xFF22D3EE),
                  ),
                ),
                SizedBox(width: 9),
                Text(
                  'Luxile está pensando…',
                  style: TextStyle(color: kMuted, fontSize: 13),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _focusBar() {
    return Padding(
      padding: const EdgeInsets.fromLTRB(14, 0, 14, 4),
      child: Align(
        alignment: Alignment.centerLeft,
        child: InputChip(
          backgroundColor: kPrimaryDeep.withValues(alpha: .35),
          side: const BorderSide(color: kPrimary),
          avatar: const Icon(Icons.center_focus_strong, size: 16, color: kAccent),
          label: Text(
            'Foco: ${_typeLabel(_focusType)} · $_focusName',
            style: const TextStyle(fontSize: 12, color: kText),
          ),
          onDeleted: () => setState(() {
            _focusType = null;
            _focusId = null;
            _focusName = null;
          }),
        ),
      ),
    );
  }

  Widget _composer() {
    return SafeArea(
      top: false,
      child: Container(
        padding: const EdgeInsets.fromLTRB(12, 8, 12, 10),
        decoration: const BoxDecoration(
          color: kSurface,
          border: Border(top: BorderSide(color: kBorder)),
        ),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.end,
          children: [
            Expanded(
              child: TextField(
                controller: _input,
                minLines: 1,
                maxLines: 4,
                textInputAction: TextInputAction.send,
                onSubmitted: (_) => _send(),
                decoration: const InputDecoration(
                  hintText: 'Fale com a Luxile…',
                  prefixIcon: Icon(Icons.chat_bubble_outline, size: 18),
                  isDense: true,
                ),
              ),
            ),
            const SizedBox(width: 8),
            GestureDetector(
              onTap: _loading ? null : () => _send(),
              child: Container(
                width: 48,
                height: 48,
                decoration: BoxDecoration(
                  shape: BoxShape.circle,
                  gradient: LinearGradient(
                    colors: [
                      const Color(0xFF22D3EE).withValues(alpha: _loading ? .4 : 1),
                      kPrimary.withValues(alpha: _loading ? .4 : 1),
                    ],
                  ),
                ),
                child: const Icon(Icons.auto_awesome, color: Colors.white, size: 21),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _QuickTile extends StatelessWidget {
  final String label;
  final IconData icon;
  final Color color;
  final VoidCallback onTap;

  const _QuickTile({
    required this.label,
    required this.icon,
    required this.color,
    required this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    return InkWell(
      onTap: onTap,
      borderRadius: BorderRadius.circular(16),
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 10),
        decoration: BoxDecoration(
          borderRadius: BorderRadius.circular(16),
          color: kBg.withValues(alpha: .35),
          border: Border.all(color: color.withValues(alpha: .55)),
        ),
        child: Row(
          children: [
            Container(
              width: 28,
              height: 28,
              decoration: BoxDecoration(
                shape: BoxShape.circle,
                color: color.withValues(alpha: .22),
              ),
              child: Icon(icon, size: 15, color: color),
            ),
            const SizedBox(width: 7),
            Expanded(
              child: Text(
                label,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: const TextStyle(
                  color: kText,
                  fontSize: 12.5,
                  fontWeight: FontWeight.w700,
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// Mascote provisoria kenomimi cyber (ate a arte final da Luxile chegar).
class _LuxileMascot extends StatelessWidget {
  final double size;
  final Animation<double> pulse;
  final bool compact;

  const _LuxileMascot({
    required this.size,
    required this.pulse,
    this.compact = false,
  });

  @override
  Widget build(BuildContext context) {
    return AnimatedBuilder(
      animation: pulse,
      builder: (context, _) {
        final glow = .55 + .35 * pulse.value;
        return Container(
          width: size,
          height: size,
          decoration: BoxDecoration(
            shape: BoxShape.circle,
            boxShadow: [
              BoxShadow(
                color: const Color(0xFFF43F5E).withValues(alpha: .45 * glow),
                blurRadius: size * .22,
                spreadRadius: size * .03,
              ),
              BoxShadow(
                color: const Color(0xFF22D3EE).withValues(alpha: .25 * glow),
                blurRadius: size * .16,
                spreadRadius: size * .02,
              ),
            ],
            border: Border.all(
              color: const Color(0xFFF43F5E).withValues(alpha: .75),
              width: math.max(1.2, size * .035),
            ),
          ),
          clipBehavior: Clip.antiAlias,
          child: Image.asset(
            'assets/images/ui/luxile_avatar.png',
            fit: BoxFit.cover,
            alignment: Alignment.topCenter,
            errorBuilder: (_, _, _) => CustomPaint(
              painter: _MascotPainter(glow: glow, compact: compact),
            ),
          ),
        );
      },
    );
  }
}

class _MascotPainter extends CustomPainter {
  final double glow;
  final bool compact;
  _MascotPainter({required this.glow, required this.compact});

  @override
  void paint(Canvas canvas, Size size) {
    final w = size.width;
    final h = size.height;
    final cx = w / 2;
    final cy = h / 2;
    const cyan = Color(0xFF22D3EE);
    const pink = Color(0xFFF0ABFC);
    const violet = Color(0xFFA855F7);

    // aura
    final aura = Paint()
      ..shader = RadialGradient(
        colors: [
          cyan.withValues(alpha: .30 * glow),
          violet.withValues(alpha: .10 * glow),
          Colors.transparent,
        ],
      ).createShader(Rect.fromCircle(center: Offset(cx, cy), radius: w * .5));
    canvas.drawCircle(Offset(cx, cy), w * .5, aura);

    // orelhas de kenomimi
    final earPaint = Paint()..color = const Color(0xFF2A1E55);
    final earEdge = Paint()
      ..color = cyan.withValues(alpha: .9)
      ..style = PaintingStyle.stroke
      ..strokeWidth = math.max(1.2, w * .035);
    final lEar = Path()
      ..moveTo(cx - w * .26, cy - h * .12)
      ..lineTo(cx - w * .40, cy - h * .48)
      ..lineTo(cx - w * .06, cy - h * .26)
      ..close();
    final rEar = Path()
      ..moveTo(cx + w * .26, cy - h * .12)
      ..lineTo(cx + w * .40, cy - h * .48)
      ..lineTo(cx + w * .06, cy - h * .26)
      ..close();
    canvas.drawPath(lEar, earPaint);
    canvas.drawPath(rEar, earPaint);
    canvas.drawPath(lEar, earEdge);
    canvas.drawPath(rEar, earEdge);
    // brilho interno das orelhas
    final inner = Paint()..color = pink.withValues(alpha: .55);
    final lIn = Path()
      ..moveTo(cx - w * .25, cy - h * .17)
      ..lineTo(cx - w * .33, cy - h * .39)
      ..lineTo(cx - w * .12, cy - h * .25)
      ..close();
    final rIn = Path()
      ..moveTo(cx + w * .25, cy - h * .17)
      ..lineTo(cx + w * .33, cy - h * .39)
      ..lineTo(cx + w * .12, cy - h * .25)
      ..close();
    canvas.drawPath(lIn, inner);
    canvas.drawPath(rIn, inner);

    // cabeca
    final headRect = RRect.fromRectAndRadius(
      Rect.fromCenter(center: Offset(cx, cy + h * .02), width: w * .68, height: h * .64),
      Radius.circular(w * .26),
    );
    final headPaint = Paint()
      ..shader = const LinearGradient(
        begin: Alignment.topLeft,
        end: Alignment.bottomRight,
        colors: [Color(0xFF3B2A78), Color(0xFF1A1338)],
      ).createShader(headRect.outerRect);
    canvas.drawRRect(headRect, headPaint);
    canvas.drawRRect(
      headRect,
      Paint()
        ..color = violet.withValues(alpha: .9)
        ..style = PaintingStyle.stroke
        ..strokeWidth = math.max(1.2, w * .03),
    );

    // cabelo/franja cyber
    final hair = Paint()..color = pink.withValues(alpha: .85);
    final hairPath = Path()
      ..moveTo(cx - w * .27, cy - h * .12)
      ..quadraticBezierTo(cx - w * .10, cy - h * .30, cx + w * .02, cy - h * .18)
      ..quadraticBezierTo(cx + w * .16, cy - h * .32, cx + w * .28, cy - h * .10)
      ..quadraticBezierTo(cx + w * .10, cy - h * .22, cx, cy - h * .14)
      ..quadraticBezierTo(cx - w * .14, cy - h * .22, cx - w * .27, cy - h * .12)
      ..close();
    canvas.drawPath(hairPath, hair);

    // visor
    final visor = RRect.fromRectAndRadius(
      Rect.fromCenter(center: Offset(cx, cy - h * .01), width: w * .54, height: h * .20),
      Radius.circular(h * .09),
    );
    canvas.drawRRect(
      visor,
      Paint()..color = const Color(0xFF061826).withValues(alpha: .95),
    );
    canvas.drawRRect(
      visor,
      Paint()
        ..color = cyan.withValues(alpha: .75)
        ..style = PaintingStyle.stroke
        ..strokeWidth = math.max(1, w * .025),
    );
    // olhos
    final eyePaint = Paint()
      ..color = cyan.withValues(alpha: .9 + .1 * glow);
    final eyeGlow = Paint()
      ..color = cyan.withValues(alpha: .35 * glow);
    for (final dx in [-w * .12, w * .12]) {
      canvas.drawCircle(Offset(cx + dx, cy - h * .01), w * .075, eyeGlow);
      canvas.drawRRect(
        RRect.fromRectAndRadius(
          Rect.fromCenter(center: Offset(cx + dx, cy - h * .01), width: w * .085, height: h * .07),
          Radius.circular(w * .04),
        ),
        eyePaint,
      );
    }

    // headset/cyber
    final band = Paint()
      ..color = cyan.withValues(alpha: .7)
      ..style = PaintingStyle.stroke
      ..strokeWidth = math.max(1.2, w * .035);
    canvas.drawArc(
      Rect.fromCircle(center: Offset(cx, cy - h * .02), radius: w * .37),
      math.pi * 1.06,
      math.pi * .88,
      false,
      band,
    );
    for (final sx in [-1.0, 1.0]) {
      final side = Offset(cx + sx * w * .35, cy + h * .02);
      canvas.drawCircle(side, w * .065, Paint()..color = const Color(0xFF12263A));
      canvas.drawCircle(
        side,
        w * .065,
        Paint()
          ..color = cyan
          ..style = PaintingStyle.stroke
          ..strokeWidth = math.max(1, w * .025),
      );
      canvas.drawCircle(
        side,
        w * .022,
        Paint()..color = pink.withValues(alpha: .9),
      );
    }

    // boquinha
    if (!compact) {
      canvas.drawArc(
        Rect.fromCenter(center: Offset(cx, cy + h * .18), width: w * .14, height: h * .08),
        0.15,
        math.pi - 0.3,
        false,
        Paint()
          ..color = pink.withValues(alpha: .85)
          ..style = PaintingStyle.stroke
          ..strokeWidth = math.max(1, w * .025)
          ..strokeCap = StrokeCap.round,
      );
    }
  }

  @override
  bool shouldRepaint(covariant _MascotPainter old) =>
      old.glow != glow || old.compact != compact;
}
