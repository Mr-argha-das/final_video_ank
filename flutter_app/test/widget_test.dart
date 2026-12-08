import 'package:flutter_test/flutter_test.dart';

import 'package:videocall_app/theme/app_theme.dart';

void main() {
  test('App theme uses Google Sans font family', () {
    final theme = AppTheme.dark;

    expect(theme.textTheme.bodyLarge!.fontFamily, equals('Google Sans'));
  });
}
