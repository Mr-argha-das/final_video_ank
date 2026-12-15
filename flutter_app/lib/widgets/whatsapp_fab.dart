import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:url_launcher/url_launcher.dart';

import '../providers/whatsapp_provider.dart';
import 'widgets.dart';

/// Floating WhatsApp support button — admin panel me set number pe chat kholta hai.
///
/// Number `WhatsAppProvider` se aata hai. Agar admin ne number set nahi kiya ya
/// network fail hua toh button ek snackbar dikhata hai (kuch crash nahi hota).
class WhatsAppFab extends StatefulWidget {
  const WhatsAppFab({super.key});

  @override
  State<WhatsAppFab> createState() => _WhatsAppFabState();
}

class _WhatsAppFabState extends State<WhatsAppFab> {
  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!mounted) return;
      context.read<WhatsAppProvider>().load();
    });
  }

  Future<void> _open() async {
    final provider = context.read<WhatsAppProvider>();
    if (!provider.hasNumber) {
      // Admin abhi number set nahi kar paya — ek baar aur try karo
      await provider.load(force: true);
    }
    if (!mounted) return;

    final number = context.read<WhatsAppProvider>().number;
    if (number.isEmpty) {
      showSnack(context, 'WhatsApp support number abhi set nahi hai', error: true);
      return;
    }

    final uri = Uri.parse(
      'https://wa.me/$number?text=${Uri.encodeComponent("Hi OnlineDost support!")}',
    );
    try {
      final ok = await launchUrl(uri, mode: LaunchMode.externalApplication);
      if (!ok) throw Exception('launchUrl returned false');
    } catch (_) {
      if (mounted) {
        showSnack(context, 'WhatsApp nahi khul paya — number: $number', error: true);
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    return FloatingActionButton(
      heroTag: 'whatsapp_fab',
      tooltip: 'WhatsApp support',
      backgroundColor: const Color(0xFF25D366),
      foregroundColor: Colors.white,
      onPressed: _open,
      child: Image.asset(
        'assets/whatsapp_logo.png',
        width: 30,
        height: 30,
        fit: BoxFit.contain,
        errorBuilder: (_, __, ___) => const Icon(Icons.chat, color: Colors.white, size: 26),
      ),
    );
  }
}
