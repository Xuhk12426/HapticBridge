// Authorized developer-source integration for Don't Fall v1.1, MIT game code.
// Called only by its existing successful PlaySoundByIndex/SoundObject path.
// No arbitrary process hook, no Unity binary modifications, no music/UI.
using System;
using System.Collections;
using UnityEngine;
using UnityEngine.SceneManagement;
using HapticBridge.AuthorizedLegacy;
using HapticBridge.AuthorizedUnity;

public static class DontFallHooks
{
    static UnityClipFeed feed;
    static bool scheduled;
    public static void Started(MonoBehaviour owner)
    {
        if(string.IsNullOrEmpty(Environment.GetEnvironmentVariable("HB_GENERIC_EVENT_FEED")))return;
        if(feed==null)
        {
            var go=new GameObject("HapticBridge authorized game effects");
            UnityEngine.Object.DontDestroyOnLoad(go);
            feed=go.AddComponent<UnityClipFeed>();
        }
        int seconds;
        // Explicit qualification only: exercise the actual game's menu and
        // native gameplay physics, not synthetic playback or fake events.
        if(!scheduled&&int.TryParse(Environment.GetEnvironmentVariable("HB_UNITY_GAMEPLAY_SECONDS"),out seconds)&&seconds>=5&&seconds<=90)
        {scheduled=true;feed.StartCoroutine(PlayActualGame(seconds));}
    }
    static IEnumerator PlayActualGame(int seconds)
    {
        yield return new WaitForSecondsRealtime(1);
        var menu=UnityEngine.Object.FindObjectOfType<MainMenu>();
        if(menu==null){Debug.LogError("HB actual game menu unavailable");yield break;}
        Debug.Log("HB original game menu PlayGame");
        menu.PlayGame();
        yield return new WaitForSecondsRealtime(seconds);
        Debug.Log("HB original gameplay finished");
        UnityEngine.Application.Quit();
    }
    public static void Played(SoundObject sound,int index,Vector3 position)
    {
        if(feed==null||sound==null)return;
        string id;
        switch(index){
            case 2:id="ball.contact";break;
            case 3:id="ball.powered.contact";break;
            case 4:id="potion.collect";break;
            case 5:id="powerup.collect";break;
            default:return;
        }
        var listener=UnityEngine.Object.FindObjectOfType<AudioListener>();
        if(listener==null)return;
        bool accepted=feed.Begin(sound.source,sound.clip,listener.transform,position,id,PhysicalEffect.Impact);
        Debug.Log("HB actual gameplay effect "+id+" "+position+" / clip="+sound.clip.name+" "+sound.clip.loadType+" "+sound.clip.loadState+"; source="+sound.source.isPlaying+"; DSP="+AudioSettings.dspTime+"; accepted="+accepted);
    }
}
