import 'dart:async';
import 'dart:math' as math;

import 'package:flutter/material.dart';

import '../theme.dart';
import '../widgets/fx.dart';

/// Splash de invocação no estilo KAGESEKAI: campo de estrelas, círculo mágico
/// girando em perspectiva, runas, brasas e logotipo pulsando.
class SplashScreen extends StatefulWidget {
  final Widget next;
  const SplashScreen({super.key, required this.next});

  @override
  State<SplashScreen> createState() => _SplashScreenState();
}

class _SplashScreenState extends State<SplashScreen>
    with SingleTickerProviderStateMixin {
  static const _phrases = [
    'Abrindo o portal…',
    'Invocando sua história…',
    'Cruzando o limiar…',
  ];
  static const _runes = 'ᚠᚢᚦᚨᚱᚲᚷᚹᚺᚾᛁᛃ';

  late final AnimationController _c = AnimationController(
    vsync: this,
    duration: const Duration(seconds: 12),
  )..repeat();
  late final Timer _enter;
  int _phrase = 0;
  Timer? _phraseTimer;

  @override
  void initState() {
    super.initState();
    _enter = Timer(const Duration(milliseconds: 2400), _go);
    _phraseTimer = Timer.periodic(const Duration(milliseconds: 2200), (_) {
      if (mounted) setState(() => _phrase = (_phrase + 1) % _phrases.length);
    });
  }

  void _go() {
    if (!mounted) return;
    Navigator.of(context).pushReplacement(
      PageRouteBuilder(
        transitionDuration: const Duration(milliseconds: 500),
        pageBuilder: (_, _, _) => widget.next,
        transitionsBuilder: (_, anim, _, child) =>
            FadeTransition(opacity: anim, child: child),
      ),
    );
  }

  @override
  void dispose() {
    _enter.cancel();
    _phraseTimer?.cancel();
    _c.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: kBg,
      body: AnimatedBuilder(
        animation: _c,
        builder: (context, _) {
          final t = _c.value;
          return Stack(
            fit: StackFit.expand,
            children: [
              const DecoratedBox(
                decoration: BoxDecoration(
                  gradient: RadialGradient(
                    center: Alignment(0, -0.2),
                    radius: 1.1,
                    colors: [Color(0xFF1B0F44), Color(0xFF0B0719)],
                  ),
                ),
              ),
              CustomPaint(painter: _StarPainter(t)),
              const Positioned.fill(
                child: IgnorePointer(
                  child: EmberField(count: 10, color: kPrimary),
                ),
              ),
              Center(
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    SizedBox(
                      width: 260,
                      height: 260,
                      child: Stack(
                        alignment: Alignment.center,
                        children: [
                          Positioned.fill(
                            child: CustomPaint(painter: _CirclePainter(t)),
                          ),
                          Transform(
                            alignment: Alignment.center,
                            transform: Matrix4.identity()
                              ..setEntry(3, 2, 0.0018)
                              ..rotateX(1.15)
                              ..rotateZ(t * math.pi * 2),
                            child: SizedBox(
                              width: 214,
                              height: 214,
                              child: Stack(
                                children: [
                                  for (var i = 0; i < _runes.length; i++)
                                    _rune(i, t),
                                ],
                              ),
                            ),
                          ),
                          _glyph(t),
                        ],
                      ),
                    ),
                    const SizedBox(height: 26),
                    const Text(
                      'LUMINUS',
                      style: TextStyle(
                        fontFamily: kSerif,
                        fontSize: 30,
                        letterSpacing: 10,
                        fontWeight: FontWeight.w600,
                        color: kText,
                        shadows: [
                          Shadow(color: kPrimary, blurRadius: 22),
                          Shadow(color: kAccent, blurRadius: 6),
                        ],
                      ),
                    ),
                    const SizedBox(height: 22),
                    SizedBox(
                      width: 180,
                      height: 3,
                      child: ClipRRect(
                        borderRadius: BorderRadius.circular(2),
                        child: const LinearProgressIndicator(
                          minHeight: 3,
                          backgroundColor: Color(0x33FFFFFF),
                          valueColor: AlwaysStoppedAnimation(kAccent),
                        ),
                      ),
                    ),
                    const SizedBox(height: 16),
                    AnimatedSwitcher(
                      duration: const Duration(milliseconds: 400),
                      child: Text(
                        _phrases[_phrase],
                        key: ValueKey(_phrase),
                        style: const TextStyle(
                          fontFamily: kSans,
                          fontSize: 12,
                          letterSpacing: 1.6,
                          color: kMuted,
                        ),
                      ),
                    ),
                  ],
                ),
              ),
            ],
          );
        },
      ),
    );
  }

  Widget _rune(int i, double t) {
    const radius = 96.0;
    final angle = (i / _runes.length) * math.pi * 2;
    final glow = 0.35 + 0.65 * (0.5 + 0.5 * math.sin(t * math.pi * 4 + i));
    return Positioned(
      left: 107 + math.cos(angle) * radius - 9,
      top: 107 + math.sin(angle) * radius - 11,
      child: Text(
        _runes[i],
        style: TextStyle(
          fontSize: 17,
          color: Color.lerp(kPrimary, kAccent, glow)!.withValues(alpha: glow),
          shadows: const [Shadow(color: kPrimary, blurRadius: 10)],
        ),
      ),
    );
  }

  Widget _glyph(double t) {
    final pulse = 0.5 + 0.5 * math.sin(t * math.pi * 2);
    return Container(
      width: 92,
      height: 92,
      decoration: BoxDecoration(
        shape: BoxShape.circle,
        gradient: RadialGradient(
          colors: [
            kAccent.withValues(alpha: .18 + .12 * pulse),
            Colors.transparent,
          ],
        ),
      ),
      child: Icon(
        Icons.auto_stories,
        size: 44,
        color: kText,
        shadows: [
          Shadow(color: kAccent, blurRadius: 26 - 10 * pulse),
          Shadow(color: kPrimary, blurRadius: 18),
        ],
      ),
    );
  }
}

class _StarPainter extends CustomPainter {
  final double t;
  _StarPainter(this.t);

  @override
  void paint(Canvas canvas, Size size) {
    final rnd = math.Random(7);
    final paint = Paint();
    for (var i = 0; i < 74; i++) {
      final x = rnd.nextDouble() * size.width;
      final y = rnd.nextDouble() * size.height;
      final r = 0.6 + rnd.nextDouble() * 1.1;
      final phase = rnd.nextDouble() * math.pi * 2;
      final alpha =
          0.25 + 0.7 * (0.5 + 0.5 * math.sin(t * math.pi * 4 + phase));
      paint.color = (i.isEven ? Colors.white : kAccent).withValues(
        alpha: alpha,
      );
      canvas.drawCircle(Offset(x, y), r, paint);
    }
  }

  @override
  bool shouldRepaint(_StarPainter old) => old.t != t;
}

class _CirclePainter extends CustomPainter {
  final double t;
  _CirclePainter(this.t);

  @override
  void paint(Canvas canvas, Size size) {
    final center = Offset(size.width / 2, size.height / 2);
    final rect = Rect.fromCircle(center: center, radius: size.width / 2 - 8);

    final faint = Paint()
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1
      ..color = kPrimary.withValues(alpha: .35);
    canvas.drawCircle(center, size.width / 2 - 8, faint);
    canvas.drawCircle(center, size.width / 2 - 26, faint);

    final glow = Paint()
      ..style = PaintingStyle.stroke
      ..strokeWidth = 3
      ..strokeCap = StrokeCap.round
      ..shader = SweepGradient(
        colors: [
          Colors.transparent,
          kPrimary.withValues(alpha: .9),
          kAccent,
          Colors.transparent,
        ],
        stops: const [0, .45, .65, 1],
        transform: GradientRotation(t * math.pi * 2),
      ).createShader(rect);
    canvas.drawArc(rect, 0, math.pi * 2, false, glow);

    final inner = Paint()
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1.5
      ..color = kAccent.withValues(alpha: .25);
    canvas.drawArc(
      Rect.fromCircle(center: center, radius: 74),
      -t * math.pi * 2,
      math.pi * 1.2,
      false,
      inner,
    );
  }

  @override
  bool shouldRepaint(_CirclePainter old) => old.t != t;
}
