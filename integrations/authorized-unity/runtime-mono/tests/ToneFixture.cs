// Separate test plugin. Never ship or use during gameplay measurements.
using System;
using BepInEx;
using UnityEngine;

[BepInPlugin("org.hapticbridge.tests.tones", "HB tone fixture", "1.0.0")]
public sealed class ToneFixture : BaseUnityPlugin
{
    static AudioClip Tone(string name, int hz, int samples = 96000)
    {
        var clip = AudioClip.Create(name, samples, 1, 48000, false);
        float[] values = new float[samples];
        for (int i = 0; i < samples; ++i)
            values[i] = .25f * (float)Math.Sin(2 * Math.PI * hz * i / 48000);
        if (!clip.SetData(values, 0)) throw new Exception("fixture PCM unavailable");
        return clip;
    }

    static AudioSource Source(Transform listener, int side)
    {
        var source = new GameObject("Tone fixture").AddComponent<AudioSource>();
        source.transform.SetParent(listener, false);
        source.transform.localPosition = Vector3.right * side;
        source.spatialBlend = 1;
        return source;
    }

    int stage;
    float next;
    AudioSource left, right;
    void Awake()
    {
        enabled = Environment.GetEnvironmentVariable("HB_MONO_TEST_TONES") == "1";
    }

    void Update()
    {
        float now = Time.realtimeSinceStartup;
        if (now < next) return;
        switch (stage)
        {
            case 0:
                if (!System.IO.File.Exists(Environment.GetEnvironmentVariable("HB_GENERIC_EVENT_FEED") + ".go")) return;
                var listener = FindObjectOfType<AudioListener>();
                if (listener == null || !listener.isActiveAndEnabled) return;
                left = Source(listener.transform, -1);
                right = Source(listener.transform, 1);
                left.clip = Tone("fixture.left", 220);
                left.loop = true;
                left.Play();
                right.clip = Tone("fixture.never", 9000);
                right.PlayOneShot(Tone("fixture.low", 540), .5f);
                right.PlayOneShot(Tone("fixture.high", 3400));
                next = now + 2;
                break;
            case 1:
                left.Pause();
                next = now + 1;
                break;
            case 2:
                left.UnPause();
                next = now + 2;
                break;
            case 3:
                left.Stop();
                right.PlayOneShot(Tone("fixture.short", 1300, 979));
                next = now + 1;
                break;
            case 4:
                Destroy(left.gameObject);
                Destroy(right.gameObject);
                next = now + 1;
                break;
            case 5:
                Application.Quit();
                break;
        }
        ++stage;
    }
}
