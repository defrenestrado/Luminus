import 'package:flutter/material.dart';

import '../api.dart';
import '../theme.dart';

class GalleryScreen extends StatefulWidget {
  final int? storyId;
  final int? characterId;
  final int? sessionId;
  final String title;

  const GalleryScreen({
    super.key,
    this.storyId,
    this.characterId,
    this.sessionId,
    this.title = 'Galeria',
  });

  @override
  State<GalleryScreen> createState() => _GalleryScreenState();
}

class _GalleryScreenState extends State<GalleryScreen> {
  late Future<List<Asset>> _future;

  @override
  void initState() {
    super.initState();
    _future = _load();
  }

  Future<List<Asset>> _load() => ApiClient.assets(
    storyId: widget.storyId,
    characterId: widget.characterId,
    sessionId: widget.sessionId,
  );

  void _reload() => setState(() => _future = _load());

  void _snack(String text) {
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(text)));
  }

  Future<void> _actions(Asset asset) async {
    await showModalBottomSheet<void>(
      context: context,
      backgroundColor: kSurface,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(22)),
      ),
      builder: (ctx) => SafeArea(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(20, 14, 20, 22),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                '${asset.role} · ${asset.rating}',
                style: const TextStyle(fontWeight: FontWeight.w700),
              ),
              const SizedBox(height: 6),
              if (asset.prompt.isNotEmpty)
                Text(
                  asset.prompt,
                  maxLines: 4,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(
                    color: kMuted,
                    fontSize: 12,
                    height: 1.4,
                  ),
                ),
              const SizedBox(height: 6),
              Text(
                'seed ${asset.seed} · custo ${asset.cost} · '
                '${asset.path.split('/').last}',
                style: const TextStyle(color: kMuted, fontSize: 11),
              ),
              const SizedBox(height: 12),
              if (widget.storyId != null)
                ListTile(
                  dense: true,
                  leading: const Icon(Icons.theater_comedy_outlined),
                  title: const Text('Usar como cena do capítulo'),
                  onTap: () async {
                    try {
                      await ApiClient.setStoryScene(
                        widget.storyId!,
                        asset.path,
                      );
                      if (ctx.mounted) Navigator.pop(ctx);
                      _snack('Cena aplicada à sessão mais recente.');
                    } catch (e) {
                      _snack(ApiClient.friendly(e));
                    }
                  },
                ),
              if (widget.storyId != null)
                ListTile(
                  dense: true,
                  leading: const Icon(Icons.book_outlined),
                  title: const Text('Usar como capa da história'),
                  onTap: () async {
                    try {
                      await ApiClient.setStoryCover(
                        widget.storyId!,
                        asset.path,
                      );
                      if (ctx.mounted) Navigator.pop(ctx);
                      _snack('Capa atualizada.');
                    } catch (e) {
                      _snack(ApiClient.friendly(e));
                    }
                  },
                ),
              if (asset.characterId != null)
                ListTile(
                  dense: true,
                  leading: const Icon(Icons.account_circle_outlined),
                  title: const Text('Usar como avatar do personagem'),
                  onTap: () async {
                    try {
                      await ApiClient.setCharacterAvatar(
                        asset.characterId!,
                        asset.path,
                      );
                      if (ctx.mounted) Navigator.pop(ctx);
                      _snack('Avatar atualizado.');
                    } catch (e) {
                      _snack(ApiClient.friendly(e));
                    }
                  },
                ),
              ListTile(
                dense: true,
                leading: const Icon(Icons.delete_outline, color: kDanger),
                title: const Text('Apagar da galeria'),
                onTap: () async {
                  try {
                    await ApiClient.deleteAsset(asset.id);
                    if (ctx.mounted) Navigator.pop(ctx);
                    _reload();
                  } catch (e) {
                    _snack(ApiClient.friendly(e));
                  }
                },
              ),
            ],
          ),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: kBg,
      appBar: AppBar(title: Text(widget.title)),
      body: FutureBuilder<List<Asset>>(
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
          final items = snap.data ?? const <Asset>[];
          if (items.isEmpty) {
            return const Center(
              child: Padding(
                padding: EdgeInsets.all(32),
                child: Text(
                  'Nada na galeria ainda.\nGere uma capa ou um retrato e ela '
                  'aparece aqui com custo e prompt.',
                  textAlign: TextAlign.center,
                  style: TextStyle(color: kMuted, height: 1.5),
                ),
              ),
            );
          }
          return GridView.builder(
            padding: const EdgeInsets.all(10),
            gridDelegate: const SliverGridDelegateWithFixedCrossAxisCount(
              crossAxisCount: 3,
              mainAxisSpacing: 8,
              crossAxisSpacing: 8,
              childAspectRatio: .72,
            ),
            itemCount: items.length,
            itemBuilder: (_, i) {
              final a = items[i];
              return GestureDetector(
                onTap: () => _actions(a),
                child: ClipRRect(
                  borderRadius: BorderRadius.circular(10),
                  child: Image.network(
                    ApiClient.mediaUrl(a.thumb.isNotEmpty ? a.thumb : a.path),
                    fit: BoxFit.cover,
                    errorBuilder: (_, _, _) => const ColoredBox(
                      color: kSurface2,
                      child: Icon(Icons.broken_image, color: kMuted),
                    ),
                  ),
                ),
              );
            },
          );
        },
      ),
    );
  }
}
