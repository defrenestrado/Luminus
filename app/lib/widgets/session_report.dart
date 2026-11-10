import 'package:flutter/material.dart';

import '../theme.dart';

Map<String, dynamic> _map(Object? value) {
  if (value is Map) {
    return value.map((k, v) => MapEntry(k.toString(), v));
  }
  return const {};
}

num _num(Object? value) => value is num ? value : 0;

String _duration(num seconds) {
  final total = seconds.toInt();
  if (total < 60) return '${total}s';
  final minutes = total ~/ 60;
  final rest = total % 60;
  return '${minutes}m ${rest}s';
}

class SessionReport extends StatelessWidget {
  final Map<String, dynamic> data;
  const SessionReport({super.key, required this.data});

  @override
  Widget build(BuildContext context) {
    final totals = _map(data['totals']);
    final timing = _map(data['timing']);
    final kpis = _map(data['kpis']);
    final turns = _num(totals['turns']).toInt();
    final rolls = _num(totals['rolls']).toInt();
    final regens = _num(totals['regens']).toInt();
    final destiny = _num(totals['destiny']).toInt();
    final contradictions = _num(totals['contradictions']).toInt();
    final diceRate = (_num(totals['dice_rate']) * 100).round();
    final regenRate = (_num(totals['regen_rate']) * 100).round();
    final latency = _num(timing['turn_p95_seconds']);
    final resume = _num(timing['resume_median_seconds']);
    final session = _duration(_num(timing['session_seconds']));

    final rows = <Widget>[
      _Kpi(
        label: 'Turnos',
        value: '$turns',
        target: 'meta 10+',
        ok: kpis['turns_10plus'] == true,
      ),
      _Kpi(
        label: 'Dado',
        value: '$diceRate%',
        target: '$rolls/$turns · meta 15–35%',
        ok: kpis['dice_15_35'] == true,
      ),
      _Kpi(
        label: 'Regenerações',
        value: '$regenRate%',
        target: '$regens · meta < 10%',
        ok: kpis['regen_under_10'] == true,
      ),
      _Kpi(
        label: 'Contradições',
        value: '$contradictions',
        target: 'meta 0',
        ok: kpis['no_contradictions'] == true,
      ),
      _Kpi(
        label: 'Latência p95',
        value: '${latency.toStringAsFixed(0)}s',
        target: 'por turno',
      ),
      _Kpi(
        label: 'Lacuna de retomada',
        value: _duration(resume),
        target: 'mediana entre turnos',
      ),
      _Kpi(label: 'Duração', value: session, target: 'primeira à última cena'),
      _Kpi(label: 'Destino', value: '$destiny', target: 'usos no capítulo'),
    ];

    return ListView(
      shrinkWrap: true,
      physics: const NeverScrollableScrollPhysics(),
      children: [
        const Text(
          'Relatório da sessão',
          style: TextStyle(fontSize: 18, fontWeight: FontWeight.w800),
        ),
        const SizedBox(height: 3),
        const Text(
          'KPIs calculados do que ficou persistido: mensagens, eventos e '
          'checagens de consistência.',
          style: TextStyle(color: kMuted, fontSize: 12, height: 1.4),
        ),
        const SizedBox(height: 14),
        for (final row in rows) ...[row, const SizedBox(height: 8)],
      ],
    );
  }
}

class _Kpi extends StatelessWidget {
  final String label;
  final String value;
  final String target;
  final bool? ok;
  const _Kpi({
    required this.label,
    required this.value,
    required this.target,
    this.ok,
  });

  @override
  Widget build(BuildContext context) {
    final color = ok == null
        ? kText
        : ok!
        ? kAccent
        : kDanger;
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
      decoration: BoxDecoration(
        color: kSurface2.withValues(alpha: .55),
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: kBorder),
      ),
      child: Row(
        children: [
          Icon(
            ok == null
                ? Icons.insights_outlined
                : ok!
                ? Icons.check_circle_outline
                : Icons.error_outline,
            size: 16,
            color: color,
          ),
          const SizedBox(width: 9),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  label,
                  style: const TextStyle(
                    fontSize: 12.5,
                    fontWeight: FontWeight.w600,
                  ),
                ),
                Text(
                  target,
                  style: const TextStyle(color: kMuted, fontSize: 10.5),
                ),
              ],
            ),
          ),
          Text(
            value,
            style: TextStyle(
              color: color,
              fontSize: 16,
              fontWeight: FontWeight.w800,
            ),
          ),
        ],
      ),
    );
  }
}
