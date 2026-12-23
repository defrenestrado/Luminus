import 'package:flutter/material.dart';

import '../api.dart';
import '../theme.dart';
import 'assistant_screen.dart';
import 'chat_screen.dart';
import 'gallery_screen.dart';

class StoryDetailScreen extends StatefulWidget {
  final Story story;
  const StoryDetailScreen({super.key, required this.story});

  @override
  State<StoryDetailScreen> createState() => _StoryDetailScreenState();
}

class _StoryDetailScreenState extends State<StoryDetailScreen> {
  late Future<void> _future;
  late Story _story;
  List<Character> _characters = const [];
  List<Session> _sessions = const [];
  List<Asset> _assets = const [];
  bool _starting = false;

  @override
  void initState() {
    super.initState();
    _story = widget.story;
    _future = _load();
  }

  Future<void> _load() async {
    final results = await Future.wait([
      ApiClient.story(_story.id),
      ApiClient.characters(kind: 'npc'),
      ApiClient.storySessions(_story.id),
      ApiClient.assets(storyId: _story.id, limit: 24),
    ]);
    if (!mounted) return;
    setState(() {
      _story = results[0] as Story;
      _characters = results[1] as List<Character>;
      _sessions = results[2] as List<Session>;
      _assets = results[3] as List<Asset>;
    });
  }

  void _snack(String text) {
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(text)));
  }

  Character? _characterOf(int id) {
    for (final c in _characters) {
      if (c.id == id) return c;
    }
    return null;
  }

  Future<void> _play() async {
    if (_starting) return;
    setState(() => _starting = true);
    try {
      final session = await ApiClient.startStory(_story.id);
      final character = await ApiClient.character(session.characterId);
      if (!mounted) return;
      await Navigator.of(context).push(
        MaterialPageRoute(
          builder: (_) => ChatScreen(character: character, session: session),
        ),
      );
      _future = _load();
    } catch (e) {
      _snack(ApiClient.friendly(e));
    } finally {
      if (mounted) setState(() => _starting = false);
    }
  }

  Future<void> _continue(Session session) async {
    try {
      final character = await ApiClient.character(session.characterId);
      if (!mounted) return;
      await Navigator.of(context).push(
        MaterialPageRoute(
          builder: (_) => ChatScreen(character: character, session: session),
        ),
      );
      _future = _load();
    } catch (e) {
      _snack(ApiClient.friendly(e));
    }
  }

  Future<void> _publish() async {
    final labels = {
      'private': 'Privada — só você',
      'unlisted': 'Não listada — quem tem o link',
      'public': 'Pública — aparece na lista',
    };
    final visibility = await showDialog<String>(
      context: context,
      builder: (ctx) => SimpleDialog(
        backgroundColor: kSurface,
        title: const Text('Visibilidade'),
        children: [
          for (final entry in labels.entries)
            ListTile(
              dense: true,
              leading: Icon(
                entry.key == _story.visibility
                    ? Icons.radio_button_checked
                    : Icons.radio_button_unchecked,
                size: 20,
                color: entry.key == _story.visibility ? kAccent : kMuted,
              ),
              title: Text(entry.value),
              onTap: () => Navigator.pop(ctx, entry.key),
            ),
          const Padding(
            padding: EdgeInsets.fromLTRB(16, 4, 16, 10),
            child: Text(
              'Publicar não revisa o conteúdo: o gate de rating entra na '
              'Onda 2.',
              style: TextStyle(color: kMuted, fontSize: 11.5, height: 1.4),
            ),
          ),
        ],
      ),
    );
    if (visibility == null) return;
    try {
      final updated = await ApiClient.publishStory(_story.id, visibility);
      if (!mounted) return;
      setState(() => _story = updated);
      _snack('Visibilidade: ${_story.visibility}.');
    } catch (e) {
      _snack(ApiClient.friendly(e));
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: kBg,
      appBar: AppBar(
        title: Text(_story.title),
        actions: [
          IconButton(
            tooltip: 'Conversar com a Luxile sobre esta história',
            onPressed: () => openLuxile(
              context,
              contextType: 'story',
              contextId: _story.id,
              contextLabel: _story.title,
            ),
            icon: const Icon(Icons.auto_awesome, color: kAccent),
          ),
          IconButton(
            tooltip: 'Visibilidade',
            onPressed: _publish,
            icon: const Icon(Icons.visibility_outlined),
          ),
        ],
      ),
      body: FutureBuilder<void>(
        future: _future,
        builder: (context, snap) {
          if (snap.connectionState == ConnectionState.waiting) {
            return const Center(child: CircularProgressIndicator());
          }
          if (snap.hasError) {
            return Center(
              child: Text(
                ApiClient.friendly(snap.error!),
                style: const TextStyle(color: kMuted),
              ),
            );
          }
          return ListView(
            padding: const EdgeInsets.fromLTRB(16, 12, 16, 32),
            children: [
              _cover(),
              const SizedBox(height: 14),
              Row(
                children: [
                  Expanded(
                    child: Text(
                      _story.title,
                      style: const TextStyle(
                        fontSize: 22,
                        fontWeight: FontWeight.w800,
                      ),
                    ),
                  ),
                  _ratingChip(_story.rating),
                ],
              ),
              const SizedBox(height: 6),
              Text(
                '${_story.visibility} · ${_story.reviewState} · '
                '${_story.castIds.length} no elenco',
                style: const TextStyle(color: kMuted, fontSize: 11.5),
              ),
              const SizedBox(height: 12),
              Text(
                _story.description,
                style: const TextStyle(fontSize: 14, height: 1.5),
              ),
              if (_story.tags.isNotEmpty) ...[
                const SizedBox(height: 12),
                Wrap(
                  spacing: 6,
                  runSpacing: 6,
                  children: [
                    for (final t in _story.tags)
                      Container(
                        padding: const EdgeInsets.symmetric(
                          horizontal: 8,
                          vertical: 3,
                        ),
                        decoration: BoxDecoration(
                          color: kSurface2,
                          borderRadius: BorderRadius.circular(20),
                        ),
                        child: Text(
                          t,
                          style: const TextStyle(fontSize: 11, color: kMuted),
                        ),
                      ),
                  ],
                ),
              ],
              const SizedBox(height: 16),
              Row(
                children: [
                  Expanded(
                    child: FilledButton.icon(
                      onPressed: _starting ? null : _play,
                      icon: _starting
                          ? const SizedBox(
                              width: 16,
                              height: 16,
                              child: CircularProgressIndicator(strokeWidth: 2),
                            )
                          : const Icon(Icons.play_arrow),
                      label: Text(_starting ? 'Abrindo...' : 'Jogar'),
                    ),
                  ),
                  if (_sessions.isNotEmpty) ...[
                    const SizedBox(width: 10),
                    Expanded(
                      child: OutlinedButton.icon(
                        onPressed: () => _continue(_sessions.first),
                        icon: const Icon(Icons.history),
                        label: const Text('Continuar'),
                      ),
                    ),
                  ],
                ],
              ),
              const SizedBox(height: 10),
              OutlinedButton.icon(
                onPressed: () => openLuxile(
                  context,
                  contextType: 'story',
                  contextId: _story.id,
                  contextLabel: _story.title,
                ),
                icon: const Icon(Icons.auto_awesome, size: 18, color: kAccent),
                label: const Text('Conversar com a Luxile sobre esta história'),
              ),
              if (_sessions.isNotEmpty) ...[
                const SizedBox(height: 18),
                const Text(
                  'Sessões',
                  style: TextStyle(fontSize: 16, fontWeight: FontWeight.w700),
                ),
                const SizedBox(height: 6),
                for (final s in _sessions.take(5))
                  ListTile(
                    contentPadding: EdgeInsets.zero,
                    dense: true,
                    leading: const Icon(Icons.chat_bubble_outline, size: 18),
                    title: Text(
                      s.title,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                    ),
                    subtitle: Text(
                      '${s.turnCount} turnos',
                      style: const TextStyle(fontSize: 11),
                    ),
                    trailing: const Icon(Icons.chevron_right, size: 18),
                    onTap: () => _continue(s),
                  ),
              ],
              const SizedBox(height: 18),
              _narrativeSection(),
              const SizedBox(height: 18),
              Row(
                children: [
                  const Expanded(
                    child: Text(
                      'Elenco',
                      style: TextStyle(
                        fontSize: 16,
                        fontWeight: FontWeight.w700,
                      ),
                    ),
                  ),
                  Text(
                    '${_story.castIds.length}',
                    style: const TextStyle(color: kMuted, fontSize: 12),
                  ),
                ],
              ),
              const SizedBox(height: 8),
              if (_story.castIds.isEmpty)
                const Text(
                  'Sem elenco. Edite a história para adicionar personagens.',
                  style: TextStyle(color: kMuted, fontSize: 12),
                )
              else
                SizedBox(
                  height: 92,
                  child: ListView.separated(
                    scrollDirection: Axis.horizontal,
                    itemCount: _story.castIds.length,
                    separatorBuilder: (_, _) => const SizedBox(width: 10),
                    itemBuilder: (_, i) {
                      final c = _characterOf(_story.castIds[i]);
                      return SizedBox(
                        width: 68,
                        child: InkWell(
                          borderRadius: BorderRadius.circular(14),
                          onTap: c == null
                              ? null
                              : () => openLuxile(
                                  context,
                                  contextType: 'character',
                                  contextId: c.id,
                                  contextLabel: c.name,
                                ),
                          child: Column(
                            children: [
                              CircleAvatar(
                                radius: 24,
                                backgroundColor: kSurface2,
                                backgroundImage: c == null || c.avatar.isEmpty
                                    ? null
                                    : NetworkImage(ApiClient.mediaUrl(c.avatar)),
                                child: c == null || c.avatar.isEmpty
                                    ? Text(
                                        c?.name.isNotEmpty == true
                                            ? c!.name[0]
                                            : '?',
                                      )
                                    : null,
                              ),
                              const SizedBox(height: 4),
                              Text(
                                c?.name ?? '#${_story.castIds[i]}',
                                maxLines: 1,
                                overflow: TextOverflow.ellipsis,
                                textAlign: TextAlign.center,
                                style: const TextStyle(fontSize: 10.5),
                              ),
                            ],
                          ),
                        ),
                      );
                    },
                  ),
                ),
              const SizedBox(height: 18),
              Row(
                children: [
                  const Expanded(
                    child: Text(
                      'Galeria',
                      style: TextStyle(
                        fontSize: 16,
                        fontWeight: FontWeight.w700,
                      ),
                    ),
                  ),
                  TextButton(
                    onPressed: () => Navigator.of(context).push(
                      MaterialPageRoute(
                        builder: (_) => GalleryScreen(
                          storyId: _story.id,
                          title: _story.title,
                        ),
                      ),
                    ),
                    child: const Text('Abrir'),
                  ),
                ],
              ),
              if (_assets.isEmpty)
                const Text(
                  'Nenhuma mídia ainda. Gere uma capa no Estúdio e ela aparece '
                  'aqui.',
                  style: TextStyle(color: kMuted, fontSize: 12),
                )
              else
                SizedBox(
                  height: 110,
                  child: ListView.separated(
                    scrollDirection: Axis.horizontal,
                    itemCount: _assets.length,
                    separatorBuilder: (_, _) => const SizedBox(width: 8),
                    itemBuilder: (_, i) {
                      final a = _assets[i];
                      return ClipRRect(
                        borderRadius: BorderRadius.circular(10),
                        child: Image.network(
                          ApiClient.mediaUrl(a.path),
                          width: 78,
                          fit: BoxFit.cover,
                          errorBuilder: (_, _, _) => const SizedBox(
                            width: 78,
                            child: ColoredBox(
                              color: kSurface2,
                              child: Icon(
                                Icons.broken_image,
                                color: kMuted,
                                size: 18,
                              ),
                            ),
                          ),
                        ),
                      );
                    },
                  ),
                ),
            ],
          );
        },
      ),
    );
  }

  Widget _narrativeSection() {
    final arcs = _story.narrative['arcs'];
    final rules = _story.narrative['rules'];
    if (arcs is! List || arcs.isEmpty) return const SizedBox.shrink();
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const Text(
          'Narrativa',
          style: TextStyle(fontSize: 16, fontWeight: FontWeight.w700),
        ),
        const SizedBox(height: 6),
        for (final act in arcs)
          if (act is Map)
            ExpansionTile(
              tilePadding: EdgeInsets.zero,
              childrenPadding: const EdgeInsets.only(left: 6, bottom: 6),
              title: Text(
                'Ato ${act['act'] ?? '?'} — ${act['name'] ?? ''}',
                style: const TextStyle(
                  fontSize: 13.5,
                  fontWeight: FontWeight.w600,
                ),
              ),
              subtitle: Text(
                '${(act['chapters'] as List?)?.length ?? 0} capítulos',
                style: const TextStyle(color: kMuted, fontSize: 11),
              ),
              children: [
                for (final ch in (act['chapters'] as List?) ?? const [])
                  if (ch is Map)
                    Padding(
                      padding: const EdgeInsets.only(bottom: 10),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            'Cap. ${ch['n'] ?? '?'} — ${ch['title'] ?? ''}',
                            style: const TextStyle(
                              fontSize: 12.5,
                              fontWeight: FontWeight.w600,
                            ),
                          ),
                          for (final beat in (ch['beats'] as List?) ?? const [])
                            Padding(
                              padding: const EdgeInsets.only(top: 2),
                              child: Text(
                                '• $beat',
                                style: const TextStyle(
                                  color: kMuted,
                                  fontSize: 11.5,
                                  height: 1.4,
                                ),
                              ),
                            ),
                        ],
                      ),
                    ),
              ],
            ),
        if (rules is List && rules.isNotEmpty)
          ExpansionTile(
            tilePadding: EdgeInsets.zero,
            title: const Text(
              'Regras do mundo',
              style: TextStyle(fontSize: 13.5, fontWeight: FontWeight.w600),
            ),
            children: [
              for (final rule in rules)
                Padding(
                  padding: const EdgeInsets.only(bottom: 6),
                  child: Text(
                    '• $rule',
                    style: const TextStyle(
                      color: kMuted,
                      fontSize: 11.5,
                      height: 1.4,
                    ),
                  ),
                ),
            ],
          ),
      ],
    );
  }

  Widget _cover() {
    return ClipRRect(
      borderRadius: BorderRadius.circular(18),
      child: SizedBox(
        height: 260,
        width: double.infinity,
        child: _story.cover.isEmpty
            ? const ColoredBox(
                color: kSurface2,
                child: Icon(Icons.menu_book, size: 56, color: kMuted),
              )
            : Image.network(
                ApiClient.mediaUrl(_story.cover),
                fit: BoxFit.cover,
                errorBuilder: (_, _, _) => const ColoredBox(
                  color: kSurface2,
                  child: Icon(Icons.menu_book, size: 56, color: kMuted),
                ),
              ),
      ),
    );
  }

  Widget _ratingChip(String rating) {
    final color = rating == '18+'
        ? kDanger
        : rating == 'm17'
        ? kAccent
        : kMuted;
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 3),
      decoration: BoxDecoration(
        color: color.withValues(alpha: .15),
        borderRadius: BorderRadius.circular(20),
        border: Border.all(color: color.withValues(alpha: .5)),
      ),
      child: Text(
        rating == '18+' ? '18+' : rating.toUpperCase(),
        style: TextStyle(
          color: color,
          fontSize: 10.5,
          fontWeight: FontWeight.w700,
        ),
      ),
    );
  }
}
