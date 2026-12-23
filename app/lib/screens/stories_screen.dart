import 'package:flutter/material.dart';

import '../api.dart';
import '../theme.dart';
import 'chat_screen.dart';
import 'story_detail_screen.dart';

class StoriesScreen extends StatefulWidget {
  const StoriesScreen({super.key});

  @override
  State<StoriesScreen> createState() => _StoriesScreenState();
}

class _StoriesScreenState extends State<StoriesScreen> {
  late Future<List<Story>> _future;
  List<World> _worlds = const [];
  List<Character> _characters = const [];

  @override
  void initState() {
    super.initState();
    _future = _load();
  }

  Future<List<Story>> _load() async {
    final results = await Future.wait([
      ApiClient.stories(),
      ApiClient.worlds(),
      ApiClient.characters(kind: 'npc'),
    ]);
    _worlds = results[1] as List<World>;
    _characters = results[2] as List<Character>;
    return results[0] as List<Story>;
  }

  void _reload() {
    setState(() => _future = _load());
  }

  void _snack(String text) {
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(text)));
  }

  Future<void> _play(Story story) async {
    try {
      final session = await ApiClient.startStory(story.id);
      final character = await ApiClient.character(session.characterId);
      if (!mounted) return;
      await Navigator.of(context).push(
        MaterialPageRoute(
          builder: (_) => ChatScreen(character: character, session: session),
        ),
      );
      _reload();
    } catch (e) {
      _snack(ApiClient.friendly(e));
    }
  }

  Future<void> _create() async {
    final title = TextEditingController();
    final description = TextEditingController();
    final opening = TextEditingController();
    final tags = TextEditingController();
    String rating = 'sfw';
    int? worldId;
    final selected = <int>{};
    final created = await showDialog<bool>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setLocal) => AlertDialog(
          backgroundColor: kSurface,
          title: const Text('Nova história'),
          content: SizedBox(
            width: 460,
            child: SingleChildScrollView(
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  TextField(
                    controller: title,
                    decoration: const InputDecoration(labelText: 'Título'),
                  ),
                  const SizedBox(height: 10),
                  TextField(
                    controller: description,
                    maxLines: 2,
                    decoration: const InputDecoration(labelText: 'Descrição'),
                  ),
                  const SizedBox(height: 10),
                  DropdownButtonFormField<int?>(
                    initialValue: worldId,
                    decoration: const InputDecoration(labelText: 'Mundo'),
                    items: [
                      const DropdownMenuItem<int?>(
                        value: null,
                        child: Text('Sem mundo'),
                      ),
                      for (final w in _worlds)
                        DropdownMenuItem<int?>(
                          value: w.id,
                          child: Text(w.name),
                        ),
                    ],
                    onChanged: (v) => setLocal(() => worldId = v),
                  ),
                  const SizedBox(height: 10),
                  DropdownButtonFormField<String>(
                    initialValue: rating,
                    decoration: const InputDecoration(labelText: 'Rating'),
                    items: const [
                      DropdownMenuItem(value: 'sfw', child: Text('SFW')),
                      DropdownMenuItem(value: 'm17', child: Text('M17')),
                      DropdownMenuItem(value: '18+', child: Text('18+')),
                    ],
                    onChanged: (v) => setLocal(() => rating = v ?? 'sfw'),
                  ),
                  const SizedBox(height: 10),
                  TextField(
                    controller: tags,
                    decoration: const InputDecoration(
                      labelText: 'Tags (separadas por vírgula)',
                    ),
                  ),
                  const SizedBox(height: 14),
                  const Text(
                    'Elenco',
                    style: TextStyle(fontWeight: FontWeight.w700),
                  ),
                  const SizedBox(height: 6),
                  if (_characters.isEmpty)
                    const Text(
                      'Crie NPCs primeiro.',
                      style: TextStyle(color: kMuted, fontSize: 12),
                    )
                  else
                    Wrap(
                      spacing: 6,
                      runSpacing: 2,
                      children: [
                        for (final c in _characters)
                          FilterChip(
                            label: Text(c.name),
                            selected: selected.contains(c.id),
                            onSelected: (on) => setLocal(
                              () => on
                                  ? selected.add(c.id)
                                  : selected.remove(c.id),
                            ),
                          ),
                      ],
                    ),
                  const SizedBox(height: 14),
                  TextField(
                    controller: opening,
                    maxLines: 5,
                    decoration: const InputDecoration(
                      labelText: 'Primeira mensagem (abertura)',
                      alignLabelWithHint: true,
                    ),
                  ),
                ],
              ),
            ),
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(ctx, false),
              child: const Text('Cancelar'),
            ),
            FilledButton(
              onPressed: () async {
                if (title.text.trim().isEmpty) return;
                await ApiClient.createStory({
                  'title': title.text.trim(),
                  'description': description.text.trim(),
                  'rating': rating,
                  'world_id': worldId,
                  'tags': tags.text
                      .split(',')
                      .map((e) => e.trim())
                      .where((e) => e.isNotEmpty)
                      .toList(),
                  'opening': opening.text.trim(),
                  'cast_ids': selected.toList(),
                  'cast_map': {
                    for (var i = 0; i < selected.length; i++)
                      'C$i': selected.elementAt(i),
                  },
                  'default_character_id': selected.isEmpty
                      ? null
                      : selected.first,
                });
                if (ctx.mounted) Navigator.pop(ctx, true);
              },
              child: const Text('Criar'),
            ),
          ],
        ),
      ),
    );
    if (created == true) _reload();
  }

  Future<void> _archive(Story story) async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        backgroundColor: kSurface,
        title: Text('Arquivar ${story.title}?'),
        content: const Text('A história some da lista; as sessões continuam.'),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(ctx, false),
            child: const Text('Cancelar'),
          ),
          FilledButton(
            style: FilledButton.styleFrom(backgroundColor: kDanger),
            onPressed: () => Navigator.pop(ctx, true),
            child: const Text('Arquivar'),
          ),
        ],
      ),
    );
    if (ok != true) return;
    try {
      await ApiClient.archiveStory(story.id);
      _reload();
    } catch (e) {
      _snack(ApiClient.friendly(e));
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: kBg,
      appBar: AppBar(title: const Text('Histórias')),
      floatingActionButton: FloatingActionButton.extended(
        onPressed: _create,
        icon: const Icon(Icons.add),
        label: const Text('Nova história'),
      ),
      body: FutureBuilder<List<Story>>(
        future: _future,
        builder: (context, snap) {
          if (snap.connectionState == ConnectionState.waiting) {
            return const Center(child: CircularProgressIndicator());
          }
          if (snap.hasError) {
            return Center(
              child: Padding(
                padding: const EdgeInsets.all(24),
                child: Text(
                  ApiClient.friendly(snap.error!),
                  textAlign: TextAlign.center,
                  style: const TextStyle(color: kMuted),
                ),
              ),
            );
          }
          final stories = snap.data ?? const <Story>[];
          if (stories.isEmpty) {
            return const Center(
              child: Padding(
                padding: EdgeInsets.all(32),
                child: Text(
                  'Nenhuma história ainda.\nCrie uma com título, elenco e '
                  'primeira mensagem — como no KAGESEKAI.',
                  textAlign: TextAlign.center,
                  style: TextStyle(color: kMuted, height: 1.5),
                ),
              ),
            );
          }
          return RefreshIndicator(
            onRefresh: () async => _reload(),
            child: ListView.separated(
              padding: const EdgeInsets.fromLTRB(14, 12, 14, 90),
              itemCount: stories.length,
              separatorBuilder: (_, _) => const SizedBox(height: 10),
              itemBuilder: (_, i) => _card(stories[i]),
            ),
          );
        },
      ),
    );
  }

  Widget _card(Story story) {
    final world = _worlds
        .where((w) => w.id == story.worldId)
        .map((w) => w.name)
        .join();
    return GestureDetector(
      onTap: () async {
        await Navigator.of(context).push(
          MaterialPageRoute(builder: (_) => StoryDetailScreen(story: story)),
        );
        _reload();
      },
      child: Container(
        decoration: BoxDecoration(
          color: kSurface,
          borderRadius: BorderRadius.circular(16),
          border: Border.all(color: kBorder),
        ),
        padding: const EdgeInsets.all(12),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            ClipRRect(
              borderRadius: BorderRadius.circular(10),
              child: SizedBox(
                width: 62,
                height: 82,
                child: story.cover.isEmpty
                    ? ColoredBox(
                        color: kSurface2,
                        child: const Icon(Icons.menu_book, color: kMuted),
                      )
                    : Image.network(
                        ApiClient.mediaUrl(story.cover),
                        fit: BoxFit.cover,
                        errorBuilder: (_, _, _) => const ColoredBox(
                          color: kSurface2,
                          child: Icon(Icons.menu_book, color: kMuted),
                        ),
                      ),
              ),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      Expanded(
                        child: Text(
                          story.title,
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: const TextStyle(
                            fontSize: 15.5,
                            fontWeight: FontWeight.w700,
                          ),
                        ),
                      ),
                      _rating(story.rating),
                    ],
                  ),
                  if (world.isNotEmpty)
                    Text(
                      world,
                      style: const TextStyle(color: kMuted, fontSize: 11.5),
                    ),
                  const SizedBox(height: 4),
                  Text(
                    story.description,
                    maxLines: 2,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(
                      color: kMuted,
                      fontSize: 12.5,
                      height: 1.35,
                    ),
                  ),
                  const SizedBox(height: 8),
                  Row(
                    children: [
                      Text(
                        '${story.castIds.length} no elenco',
                        style: const TextStyle(color: kMuted, fontSize: 11.5),
                      ),
                      const Spacer(),
                      TextButton.icon(
                        onPressed: () => _play(story),
                        icon: const Icon(Icons.play_arrow, size: 18),
                        label: const Text('Jogar'),
                      ),
                      IconButton(
                        tooltip: 'Arquivar',
                        visualDensity: VisualDensity.compact,
                        onPressed: () => _archive(story),
                        icon: const Icon(
                          Icons.archive_outlined,
                          size: 18,
                          color: kMuted,
                        ),
                      ),
                    ],
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _rating(String rating) {
    final text = rating == '18+' ? '18+' : rating.toUpperCase();
    final color = rating == '18+'
        ? kDanger
        : rating == 'm17'
        ? kAccent
        : kMuted;
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 7, vertical: 2),
      decoration: BoxDecoration(
        color: color.withValues(alpha: .15),
        borderRadius: BorderRadius.circular(20),
        border: Border.all(color: color.withValues(alpha: .5)),
      ),
      child: Text(
        text,
        style: TextStyle(
          color: color,
          fontSize: 10,
          fontWeight: FontWeight.w700,
        ),
      ),
    );
  }
}
