import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:__PROJECT_SLUG__/main.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  const channel = MethodChannel('com.aivexus/ram_snapshot');
  final messenger = TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger;

  tearDown(() => messenger.setMockMethodCallHandler(channel, null));

  testWidgets('one local native snapshot only after explicit action', (tester) async {
    var count = 0;
    messenger.setMockMethodCallHandler(channel, (call) async {
      count++;
      expect(call.method, 'read');
      expect(call.arguments, isNull);
      return <String, Object>{'availableMb': 2450, 'totalMb': 8000, 'pressure': 'NORMAL'};
    });
    await tester.pumpWidget(const AivexusApp(locale: Locale('en')));
    await tester.pumpAndSettle();
    expect(count, 0);
    expect(find.text('Check RAM'), findsOneWidget);
    await tester.tap(find.text('Check RAM'));
    await tester.pumpAndSettle();
    expect(count, 1);
    expect(find.text('Available RAM: 2450 / 8000 MiB · Normal'), findsOneWidget);
    await tester.pump(const Duration(seconds: 30));
    expect(count, 1);
  });

  testWidgets('invalid or failed reading clears earlier data, never fabricates', (tester) async {
    var count = 0;
    messenger.setMockMethodCallHandler(channel, (_) async {
      count++;
      if (count == 1) return <String, Object>{'availableMb': 10, 'totalMb': 8000, 'pressure': 'CRITICAL'};
      if (count == 2) return <String, Object>{'availableMb': -1, 'totalMb': 8000, 'pressure': 'NORMAL'};
      throw PlatformException(code: 'unavailable');
    });
    await tester.pumpWidget(const AivexusApp(locale: Locale('en')));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Check RAM'));
    await tester.pumpAndSettle();
    expect(find.text('Available RAM: 10 / 8000 MiB · Critical'), findsOneWidget);
    await tester.tap(find.text('Check RAM'));
    await tester.pumpAndSettle();
    expect(find.text('Available RAM: 10 / 8000 MiB · Critical'), findsNothing);
    expect(find.text('Reading unavailable'), findsOneWidget);
    await tester.tap(find.text('Check RAM'));
    await tester.pumpAndSettle();
    expect(find.text('Reading unavailable'), findsOneWidget);
    expect(tester.takeException(), isNull);
  });
}
