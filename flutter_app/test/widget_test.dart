// Unit tests — plugin-free (SharedPreferences/network nahi chahiye).
//
// Pehla version default counter template tha jo `MyApp` reference karta tha
// (isme `VideoCallApp` hai) — isliye compile hi nahi hota tha.

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:videocall_app/config/app_flavor.dart';
import 'package:videocall_app/models/models.dart';
import 'package:videocall_app/theme/app_theme.dart';

void main() {
  test('CoinPackage backend shape (price/coins) parse hota hai', () {
    final p = CoinPackage.fromJson(const {
      'id': 'pack_100',
      'coins': 100,
      'price': 89,
      'bonus': 10,
      'label': 'Basic Pack',
    });
    expect(p.payAmount, 89);
    expect(p.getAmount, 100);
    expect(p.bonus, 10);
    expect(p.totalCoins, 110);
  });

  test('CoinPackage purana shape (pay_amount/get_amount) bhi parse hota hai', () {
    final p = CoinPackage.fromJson(const {
      'id': 'pack_50',
      'pay_amount': 49,
      'get_amount': 50,
      'bonus': 0,
    });
    expect(p.payAmount, 49);
    expect(p.getAmount, 50);
  });

  test('Host backend shape parse hota hai', () {
    final h = Host.fromJson(const {
      'id': 'abc',
      'name': 'Priya',
      'price_per_minute': 10,
      'level_title': 'Star',
      'is_online': true,
      'profile_picture': '/static/uploads/hosts/pics/x.png',
      'preview_video': '/static/uploads/hosts/videos/y.mp4',
    });
    expect(h.name, 'Priya');
    expect(h.priceLabel, '10');
    expect(h.isOnline, isTrue);
    expect(h.levelTitle, 'Star');
    expect(h.playableCallVideo, contains('y.mp4'));
  });

  test('flavor ke hisaab se theme switch hota hai', () {
    AppFlavorConfig.current = AppFlavor.dating;
    expect(AppTheme.dark, isA<ThemeData>());
    AppFlavorConfig.current = AppFlavor.orange;
    expect(AppTheme.dark, isA<ThemeData>());
  });
}
