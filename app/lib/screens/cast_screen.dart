import 'package:flutter/material.dart';

import '../api.dart';
import '../theme.dart';
import 'assistant_screen.dart';

class CastScreen extends StatefulWidget {
  final int sessionId;
  final String title;
  const CastScreen({super.key, required this.sessionId, this.title = 'Elenco'});

  @override
  State<CastScreen> createState() => _CastScreenState();
}

class _CastScreenState extends State<CastScreen> {
  late Future<SessionCast> _future;

  @override
  void initState() {
    super.initState();
    _future = ApiClient.sessionCast(widget.sessionId);
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: kBg,
      appBar: AppBar(title: Text(widget.title)),
      body: FutureBuilder<SessionCast>(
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
          final data = snap.data!;
          return ListView(
            padding: const EdgeInsets.fromLTRB(16, 12, 16, 28),
            children: [
              if (data.main != null)
                _person(
                  data.main!,
                  nr: data.mainNr,
                  axes: data.mainAxes,
                  vinculo: data.mainVinculo,
                  principal: true,
                ),
              if (data.cast.isEmpty)
                const Padding(
                  padding: EdgeInsets.only(top: 20),
                  child: Text(
                    'Nenhum NPC secundário no elenco. Adicione um no chat para '
                    'contracenar.',
                    style: TextStyle(
                      color: kMuted,
                      fontSize: 12.5,
                      height: 1.4,
                    ),
                  ),
                )
              else ...[
                const SizedBox(height: 16),
                const Text(
                  'No elenco',
                  style: TextStyle(fontSize: 16, fontWeight: FontWeight.w700),
                ),
                const SizedBox(height: 8),
                for (final m in data.cast)
                  _person(
                    m.character,
                    nr: m.nr,
                    axes: m.axes,
                    vinculo: m.vinculo,
                    mood: m.mood,
                  ),
              ],
            ],
          );
        },
      ),
    );
  }

  Widget _person(
    Character c, {
    required int nr,
    Map<String, int> axes = const {},
    String vinculo = '',
    String mood = '',
    bool principal = false,
  }) {
    return Container(
      margin: const EdgeInsets.only(bottom: 10),
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: kSurface,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: kBorder),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              CircleAvatar(
                radius: 22,
                backgroundColor: kSurface2,
                backgroundImage: c.avatar.isEmpty
                    ? null
                    : NetworkImage(ApiClient.mediaUrl(c.avatar)),
                child: c.avatar.isEmpty
                    ? Text(c.name.isNotEmpty ? c.name[0] : '?')
                    : null,
              ),
              const SizedBox(width: 10),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      children: [
                        Expanded(
                          child: Text(
                            c.name,
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                            style: const TextStyle(
                              fontSize: 15,
                              fontWeight: FontWeight.w700,
                            ),
                          ),
                        ),
                        if (principal)
                          const Text(
                            'principal',
                            style: TextStyle(color: kAccent, fontSize: 10.5),
                          ),
                      ],
                    ),
                    if (c.tagline.isNotEmpty)
                      Text(
                        c.tagline,
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: const TextStyle(color: kMuted, fontSize: 11.5),
                      ),
                  ],
                ),
              ),
              Text(
                'NR $nr',
                style: const TextStyle(
                  color: kAccent,
                  fontSize: 12,
                  fontWeight: FontWeight.w700,
                ),
              ),
              IconButton(
                tooltip: 'Conversar com a Luxile sobre ${c.name}',
                visualDensity: VisualDensity.compact,
                onPressed: () => openLuxile(
                  context,
                  contextType: 'character',
                  contextId: c.id,
                  contextLabel: c.name,
                ),
                icon: const Icon(Icons.auto_awesome, size: 18, color: kAccent),
              ),
            ],
          ),
          if (axes.isNotEmpty) ...[
            const SizedBox(height: 8),
            _axis('Confiança', axes['trust'] ?? 0),
            _axis('Intimidade', axes['intimacy'] ?? 0),
            _axis('Respeito', axes['respect'] ?? 0),
            _axis('Tensão', axes['tension'] ?? 0, danger: true),
          ],
          if (vinculo.isNotEmpty)
            Padding(
              padding: const EdgeInsets.only(top: 6),
              child: Text(
                '"$vinculo"',
                style: const TextStyle(
                  color: kMuted,
                  fontSize: 11.5,
                  fontStyle: FontStyle.italic,
                ),
              ),
            ),
          if (mood.isNotEmpty)
            Padding(
              padding: const EdgeInsets.only(top: 4),
              child: Text(
                'Humor: $mood',
                style: const TextStyle(color: kMuted, fontSize: 11.5),
              ),
            ),
        ],
      ),
    );
  }

  Widget _axis(String label, int value, {bool danger = false}) {
    final v = value.clamp(0, 100);
    return Padding(
      padding: const EdgeInsets.only(bottom: 5),
      child: Row(
        children: [
          SizedBox(
            width: 82,
            child: Text(
              label,
              style: const TextStyle(fontSize: 11, color: kMuted),
            ),
          ),
          Expanded(
            child: ClipRRect(
              borderRadius: BorderRadius.circular(5),
              child: LinearProgressIndicator(
                value: v / 100,
                minHeight: 5,
                backgroundColor: kSurface2,
                color: danger ? kDanger : kPrimary,
              ),
            ),
          ),
          const SizedBox(width: 6),
          SizedBox(
            width: 26,
            child: Text(
              '$v',
              textAlign: TextAlign.right,
              style: const TextStyle(fontSize: 10.5, color: kMuted),
            ),
          ),
        ],
      ),
    );
  }
}
