package dev.hapticbridge.mobile

import android.content.Context
import androidx.compose.material3.Typography
import androidx.compose.runtime.Composable
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.text.font.FontFamily
import org.json.JSONObject
import java.util.Locale

internal val FontNames = listOf("System default", "Serif", "Monospace", "Cursive")
internal val LanguageNames = listOf("System language", "English", "简体中文（预览）")
internal const val FONT_PREFERENCE = "uiFont"
internal const val LANGUAGE_PREFERENCE = "uiLanguage"
internal fun useChinese(choice: Int, locale: Locale): Boolean =
    choice == 2 || choice == 0 && locale.language == "zh" &&
        locale.script != "Hant" && locale.country !in listOf("TW","HK","MO")

internal fun loadChinese(context:Context): Map<String,String> = try {
    val json=context.assets.open("ui-zh-Hans.json").bufferedReader(Charsets.UTF_8).use { JSONObject(it.readText()) }
    json.keys().asSequence().associateWith { json.getString(it) }
} catch (_: Exception) { emptyMap() }

internal val LocalUiStrings = staticCompositionLocalOf<Map<String,String>> { emptyMap() }
private val displaySegments=Regex("[^·\n]+|[·\n]")
internal fun translateDisplay(text:String,strings:Map<String,String>):String {
    strings[text]?.let { return it }
    if(strings.isEmpty())return text
    // Compound application status lines retain data values and unknown fragments.
    return displaySegments.findAll(text).joinToString("") { match ->
        val part=match.value; val key=part.trim()
        val translated=strings[key]
        if(translated==null)part else part.takeWhile(Char::isWhitespace)+translated+part.takeLastWhile(Char::isWhitespace)
    }
}
@Composable internal fun L(text:String):String = translateDisplay(text,LocalUiStrings.current)

internal fun appTypography(choice:Int): Typography {
    val base=Typography()
    val family=when(choice) {
        1 -> FontFamily.Serif
        2 -> FontFamily.Monospace
        3 -> FontFamily.Cursive
        else -> return base
    }
    return base.copy(
        displayLarge=base.displayLarge.copy(fontFamily=family),displayMedium=base.displayMedium.copy(fontFamily=family),
        displaySmall=base.displaySmall.copy(fontFamily=family),headlineLarge=base.headlineLarge.copy(fontFamily=family),
        headlineMedium=base.headlineMedium.copy(fontFamily=family),headlineSmall=base.headlineSmall.copy(fontFamily=family),
        titleLarge=base.titleLarge.copy(fontFamily=family),titleMedium=base.titleMedium.copy(fontFamily=family),
        titleSmall=base.titleSmall.copy(fontFamily=family),bodyLarge=base.bodyLarge.copy(fontFamily=family),
        bodyMedium=base.bodyMedium.copy(fontFamily=family),bodySmall=base.bodySmall.copy(fontFamily=family),
        labelLarge=base.labelLarge.copy(fontFamily=family),labelMedium=base.labelMedium.copy(fontFamily=family),
        labelSmall=base.labelSmall.copy(fontFamily=family)
    )
}
