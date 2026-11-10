bool destinyAvailable(Map<String, dynamic>? destiny) =>
    destiny?['available'] == true;

bool canUseDestiny({
  required bool isLastAssistant,
  required bool hasReceipt,
  required Map<String, dynamic>? destiny,
  required bool sending,
}) =>
    isLastAssistant &&
    hasReceipt &&
    destinyAvailable(destiny) &&
    !sending;
