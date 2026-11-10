import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:luminus/widgets/session_report.dart';

Map<String, dynamic> _report({
  required int turns,
  required int rolls,
  required int regens,
  required int contradictions,
  required double diceRate,
  required double regenRate,
  required bool turnsOk,
  required bool diceOk,
  required bool regenOk,
  required bool contradictionsOk,
}) =>
    {
      'totals': {
        'turns': turns,
        'rolls': rolls,
        'regens': regens,
        'destiny': 0,
        'contradictions': contradictions,
        'dice_rate': diceRate,
        'regen_rate': regenRate,
      },
      'timing': {
        'session_seconds': 750,
        'turn_p95_seconds': 41.2,
        'resume_median_seconds': 46.4,
      },
      'kpis': {
        'turns_10plus': turnsOk,
        'dice_15_35': diceOk,
        'regen_under_10': regenOk,
        'no_contradictions': contradictionsOk,
      },
    };

void main() {
  testWidgets('relatório mostra KPIs dentro da meta', (tester) async {
    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: SessionReport(
            data: _report(
              turns: 12,
              rolls: 3,
              regens: 0,
              contradictions: 0,
              diceRate: 0.25,
              regenRate: 0.0,
              turnsOk: true,
              diceOk: true,
              regenOk: true,
              contradictionsOk: true,
            ),
          ),
        ),
      ),
    );

    expect(find.text('Relatório da sessão'), findsOneWidget);
    expect(find.text('Turnos'), findsOneWidget);
    expect(find.text('12'), findsOneWidget);
    expect(find.text('25%'), findsOneWidget);
    expect(find.text('3/12 · meta 15–35%'), findsOneWidget);
    expect(find.text('12m 30s'), findsOneWidget);
    expect(find.byIcon(Icons.check_circle_outline), findsNWidgets(4));
    expect(find.byIcon(Icons.error_outline), findsNothing);
  });

  testWidgets('relatório marca KPIs fora da meta', (tester) async {
    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: SessionReport(
            data: _report(
              turns: 4,
              rolls: 0,
              regens: 1,
              contradictions: 1,
              diceRate: 0.0,
              regenRate: 1.0,
              turnsOk: false,
              diceOk: false,
              regenOk: false,
              contradictionsOk: false,
            ),
          ),
        ),
      ),
    );

    expect(find.text('0%'), findsOneWidget);
    expect(find.text('100%'), findsOneWidget);
    expect(find.byIcon(Icons.error_outline), findsNWidgets(4));
    expect(find.byIcon(Icons.check_circle_outline), findsNothing);
  });

  testWidgets('relatório tolera dados ausentes', (tester) async {
    await tester.pumpWidget(
      const MaterialApp(
        home: Scaffold(body: SessionReport(data: {})),
      ),
    );

    expect(find.text('Relatório da sessão'), findsOneWidget);
    expect(find.text('Turnos'), findsOneWidget);
    expect(find.text('0'), findsWidgets);
    expect(tester.takeException(), isNull);
  });
}
