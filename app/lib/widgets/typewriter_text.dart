import 'dart:async';
import 'dart:math' as math;

import 'package:flutter/material.dart';

import '../story_text.dart';

/// Revela o texto em ritmo de máquina de escrever, com pausas leves em
/// pontuação. Tocar no texto completa a revelação.
class TypewriterText extends StatefulWidget {
  final String text;
  final TextStyle style;
  final bool streaming;
  final bool animate;
  /// Pausa a revelação (ex.: enquanto o áudio da narração é gerado) sem
  /// esconder o texto já revelado.
  final bool paused;
  final double charsPerSecond;
  final VoidCallback? onDone;

  const TypewriterText({
    super.key,
    required this.text,
    required this.style,
    this.streaming = false,
    this.animate = true,
    this.paused = false,
    this.charsPerSecond = 10,
    this.onDone,
  });

  @override
  State<TypewriterText> createState() => _TypewriterTextState();
}

class _TypewriterTextState extends State<TypewriterText> {
  Timer? _timer;
  int _revealed = 0;
  int _nextAt = 0;
  bool _notified = false;

  @override
  void initState() {
    super.initState();
    if (!widget.animate) {
      _revealed = widget.text.length;
      _notified = true;
    } else {
      _start();
    }
  }

  void _start() {
    _timer?.cancel();
    _timer = null;
    if (!widget.animate || _revealed >= widget.text.length) {
      _notifyIfDone();
      return;
    }
    _nextAt = DateTime.now().millisecondsSinceEpoch + 80;
    _timer = Timer.periodic(
      const Duration(milliseconds: 30),
      (_) => _tick(),
    );
  }

  /// Só avisa o fim quando o texto já está todo recebido e revelado.
  /// Durante o streaming ainda podem chegar novos pedaços.
  void _notifyIfDone() {
    if (_revealed >= widget.text.length && !widget.streaming) {
      _notifyDone();
    }
  }

  void _tick() {
    if (!mounted) return;
    final now = DateTime.now().millisecondsSinceEpoch;
    if (widget.paused) {
      _nextAt = now + 30;
      return;
    }
    var changed = false;
    while (_revealed < widget.text.length && now >= _nextAt) {
      final ch = widget.text[_revealed];
      _revealed++;
      changed = true;
      double delay = 1000 / math.max(1, widget.charsPerSecond);
      if ('.!?'.contains(ch)) {
        delay += 220;
      } else if (',;:—–'.contains(ch)) {
        delay += 90;
      } else if (ch == '\n') {
        delay += 140;
      }
      _nextAt += delay.round();
    }
    if (changed) setState(() {});
    if (_revealed >= widget.text.length) {
      _timer?.cancel();
      _timer = null;
      _notifyIfDone();
    }
  }

  void _notifyDone() {
    if (_notified) return;
    _notified = true;
    widget.onDone?.call();
  }

  void _complete() {
    if (_revealed >= widget.text.length) return;
    _timer?.cancel();
    _timer = null;
    setState(() => _revealed = widget.text.length);
    _notifyDone();
  }

  @override
  void didUpdateWidget(covariant TypewriterText oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.paused && !widget.paused) {
      _nextAt = DateTime.now().millisecondsSinceEpoch + 30;
    }
    if (!widget.animate) {
      _timer?.cancel();
      _timer = null;
      _revealed = widget.text.length;
      _notified = true;
      return;
    }
    if (widget.text != oldWidget.text &&
        oldWidget.text.isNotEmpty &&
        !widget.text.startsWith(oldWidget.text)) {
      _timer?.cancel();
      _timer = null;
      _revealed = 0;
      _notified = false;
      _start();
      return;
    }
    if (widget.text.length < _revealed) {
      _revealed = widget.text.length;
    }
    if (widget.text.length > _revealed) {
      _notified = false;
      if (_timer == null) _start();
    } else if (!widget.streaming && !_notified) {
      _notifyDone();
    }
  }

  @override
  void dispose() {
    _timer?.cancel();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final len = widget.text.length;
    final shown = widget.animate ? math.min(_revealed, len) : len;
    final visible = shown <= 0 ? '' : widget.text.substring(0, shown);
    final typing = widget.animate && shown < len;
    return GestureDetector(
      behavior: HitTestBehavior.translucent,
      onTap: typing ? _complete : null,
      child: StoryText(
        text: visible,
        style: widget.style,
        streaming: widget.streaming || typing,
      ),
    );
  }
}
