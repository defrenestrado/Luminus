import 'package:flutter/material.dart';
import 'package:video_player/video_player.dart';

import '../theme.dart';

class SceneVideoDialog extends StatefulWidget {
  final String url;
  const SceneVideoDialog({super.key, required this.url});

  @override
  State<SceneVideoDialog> createState() => _SceneVideoDialogState();
}

class _SceneVideoDialogState extends State<SceneVideoDialog> {
  late final VideoPlayerController _controller;
  bool _ready = false;
  String _error = '';

  @override
  void initState() {
    super.initState();
    _controller = VideoPlayerController.networkUrl(Uri.parse(widget.url));
    _init();
  }

  Future<void> _init() async {
    try {
      await _controller.initialize();
      await _controller.setLooping(true);
      await _controller.play();
      if (mounted) setState(() => _ready = true);
    } catch (e) {
      if (mounted) setState(() => _error = '$e');
    }
  }

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  void _toggle() {
    if (_controller.value.isPlaying) {
      _controller.pause();
    } else {
      _controller.play();
    }
  }

  @override
  Widget build(BuildContext context) {
    return Dialog(
      backgroundColor: kSurface,
      insetPadding: const EdgeInsets.all(12),
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(20),
        side: const BorderSide(color: kBorder),
      ),
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Row(
              children: [
                const Icon(Icons.movie_creation_outlined, color: kAccent, size: 18),
                const SizedBox(width: 8),
                const Expanded(
                  child: Text(
                    'Vídeo da cena',
                    style: TextStyle(fontWeight: FontWeight.w700),
                  ),
                ),
                IconButton(
                  visualDensity: VisualDensity.compact,
                  onPressed: () => Navigator.pop(context),
                  icon: const Icon(Icons.close),
                ),
              ],
            ),
            const SizedBox(height: 8),
            AspectRatio(
              aspectRatio: _ready && _controller.value.aspectRatio > 0
                  ? _controller.value.aspectRatio
                  : 16 / 9,
              child: ClipRRect(
                borderRadius: BorderRadius.circular(12),
                child: _error.isNotEmpty
                    ? Center(
                        child: Padding(
                          padding: const EdgeInsets.all(16),
                          child: Text(
                            'Não foi possível abrir o vídeo.\n$_error',
                            textAlign: TextAlign.center,
                            style: const TextStyle(color: kMuted, fontSize: 12),
                          ),
                        ),
                      )
                    : !_ready
                    ? const Center(child: CircularProgressIndicator())
                    : ValueListenableBuilder<VideoPlayerValue>(
                        valueListenable: _controller,
                        builder: (_, value, _) {
                          return GestureDetector(
                            onTap: _toggle,
                            child: Stack(
                              alignment: Alignment.center,
                              children: [
                                VideoPlayer(_controller),
                                if (!value.isPlaying)
                                  const Icon(
                                    Icons.play_circle_fill,
                                    size: 56,
                                    color: Colors.white70,
                                  ),
                              ],
                            ),
                          );
                        },
                      ),
              ),
            ),
            if (_ready) ...[
              const SizedBox(height: 8),
              ValueListenableBuilder<VideoPlayerValue>(
                valueListenable: _controller,
                builder: (_, value, _) {
                  return Row(
                    mainAxisAlignment: MainAxisAlignment.center,
                    children: [
                      IconButton(
                        onPressed: _toggle,
                        icon: Icon(
                          value.isPlaying ? Icons.pause : Icons.play_arrow,
                        ),
                      ),
                      IconButton(
                        onPressed: () {
                          _controller.seekTo(Duration.zero);
                          _controller.play();
                        },
                        icon: const Icon(Icons.replay),
                      ),
                    ],
                  );
                },
              ),
            ],
          ],
        ),
      ),
    );
  }
}
