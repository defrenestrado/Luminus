import 'package:flutter_test/flutter_test.dart';
import 'package:luminus/api.dart';

void main() {
  test('Choice lê dificuldade e risco do preview', () {
    final choice = Choice.fromJson({
      'text': 'Eu persuado o guarda',
      'intent': 'social',
      'label': 'Social',
      'risk': true,
      'dc': 12,
      'difficulty': 'média',
    });
    expect(choice.text, 'Eu persuado o guarda');
    expect(choice.intent, 'social');
    expect(choice.risk, isTrue);
    expect(choice.dc, 12);
    expect(choice.difficulty, 'média');
  });

  test('Choice aceita string e objeto vazio sem quebrar', () {
    expect(Choice.fromJson('- Eu recuo').text, '- Eu recuo');
    final empty = Choice.fromJson({});
    expect(empty.text, '');
    expect(empty.risk, isFalse);
    expect(empty.label, 'livre');
  });
}
