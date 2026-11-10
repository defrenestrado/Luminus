import 'package:flutter_test/flutter_test.dart';
import 'package:luminus/destiny.dart';

void main() {
  test('Destino só aparece no último teste com uso disponível', () {
    expect(
      canUseDestiny(
        isLastAssistant: true,
        hasReceipt: true,
        destiny: {'available': true},
        sending: false,
      ),
      isTrue,
    );
    expect(
      canUseDestiny(
        isLastAssistant: false,
        hasReceipt: true,
        destiny: {'available': true},
        sending: false,
      ),
      isFalse,
    );
    expect(
      canUseDestiny(
        isLastAssistant: true,
        hasReceipt: false,
        destiny: {'available': true},
        sending: false,
      ),
      isFalse,
    );
    expect(
      canUseDestiny(
        isLastAssistant: true,
        hasReceipt: true,
        destiny: {'available': false},
        sending: false,
      ),
      isFalse,
    );
    expect(
      canUseDestiny(
        isLastAssistant: true,
        hasReceipt: true,
        destiny: {'available': true},
        sending: true,
      ),
      isFalse,
    );
    expect(
      canUseDestiny(
        isLastAssistant: true,
        hasReceipt: true,
        destiny: null,
        sending: false,
      ),
      isFalse,
    );
  });
}
