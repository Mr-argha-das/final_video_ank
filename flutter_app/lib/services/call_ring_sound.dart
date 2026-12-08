import 'package:audioplayers/audioplayers.dart';

class CallRingSound {
  CallRingSound._();

  static final CallRingSound instance = CallRingSound._();

  final AudioPlayer _player = AudioPlayer();
  bool _isPlaying = false;

  Future<void> playOutgoing() async {
    await stop();
    await _player.setPlayerMode(PlayerMode.mediaPlayer);
    await _player.setReleaseMode(ReleaseMode.loop);
    await _player.setVolume(0.8);
    await _player.play(AssetSource('sounds/call_ring.wav'));
    _isPlaying = true;
  }

  Future<void> playIncoming() async {
    await playOutgoing();
  }

  Future<void> stop() async {
    if (_isPlaying) {
      await _player.stop();
      _isPlaying = false;
    }
  }
}
