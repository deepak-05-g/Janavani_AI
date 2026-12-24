package org.janavani

import org.json.JSONArray
import org.json.JSONObject
import java.math.BigDecimal
import java.time.LocalDate

private fun JSONObject.strings(key: String): List<String> =
    optJSONArray(key)?.let { array -> List(array.length()) { array.getString(it) } }.orEmpty()

internal fun digits(s: String): String =
    s.map { if (it in '೦'..'೯') '0' + (it - '೦') else it }.joinToString("")

private val digitWords = "ಸೊನ್ನೆ ಒಂದು ಎರಡು ಮೂರು ನಾಲ್ಕು ಐದು ಆರು ಏಳು ಎಂಟು ಒಂಬತ್ತು".split(" ")
private val kannadaTeens = listOf(
    "ಸೊನ್ನೆ", "ಒಂದು", "ಎರಡು", "ಮೂರು", "ನಾಲ್ಕು", "ಐದು", "ಆರು", "ಏಳು", "ಎಂಟು", "ಒಂಬತ್ತು",
    "ಹತ್ತು", "ಹನ್ನೊಂದು", "ಹನ್ನೆರಡು", "ಹದಿಮೂರು", "ಹದಿನಾಲ್ಕು", "ಹದಿನೈದು", "ಹದಿನಾರು",
    "ಹದಿನೇಳು", "ಹದಿನೆಂಟು", "ಹತ್ತೊಂಬತ್ತು",
)
private val kannadaTens = mapOf(
    20 to "ಇಪ್ಪತ್ತು", 30 to "ಮೂವತ್ತು", 40 to "ನಲವತ್ತು", 50 to "ಐವತ್ತು",
    60 to "ಅರವತ್ತು", 70 to "ಎಪ್ಪತ್ತು", 80 to "ಎಂಬತ್ತು", 90 to "ತೊಂಬತ್ತು",
)
private val kannadaCompoundTens = mapOf(
    2 to "ಇಪ್ಪತ್ತ", 3 to "ಮೂವತ್ತ", 4 to "ನಲವತ್ತ", 5 to "ಐವತ್ತ",
    6 to "ಅರವತ್ತ", 7 to "ಎಪ್ಪತ್ತ", 8 to "ಎಂಬತ್ತ", 9 to "ತೊಂಬತ್ತ",
)
private val kannadaTensSuffix = mapOf(
    1 to "ಒಂದು", 2 to "ೆರಡು", 3 to "ಮೂರು", 4 to "ನಾಲ್ಕು", 5 to "ೈದು",
    6 to "ಾರು", 7 to "ೇಳು", 8 to "ೆಂಟು", 9 to "ೊಂಬತ್ತು",
)
private val kannadaHalves = mapOf(
    0 to "ಅರ್ಧ", 1 to "ಒಂದೂವರೆ", 2 to "ಎರಡೂವರೆ", 3 to "ಮೂರೂವರೆ", 4 to "ನಾಲ್ಕೂವರೆ",
    5 to "ಐದೂವರೆ", 6 to "ಆರೂವರೆ", 7 to "ಏಳೂವರೆ", 8 to "ಎಂಟೂವರೆ", 9 to "ಒಂಬತ್ತೂವರೆ",
)

private val kannadaMultiples: Map<String, BigDecimal> = buildMap {
    for (i in 0..19) put(kannadaTeens[i], BigDecimal(i))
    for ((n, word) in kannadaTens) put(word, BigDecimal(n))
    for (t in 2..9) {
        for (u in 1..9) {
            put(kannadaCompoundTens.getValue(t) + kannadaTensSuffix.getValue(u), BigDecimal(t * 10 + u))
        }
    }
    for ((n, word) in kannadaHalves) put(word, BigDecimal("$n.5"))
    put("ಶೂನ್ಯ", BigDecimal.ZERO)
    put("ಕಾಲು", BigDecimal("0.25"))
    put("ಮುಕ್ಕಾಲು", BigDecimal("0.75"))
    put("ನೂರು", BigDecimal(100))
    put("ಎರಡು ನೂರು", BigDecimal(200))
    put("ಐದು ನೂರು", BigDecimal(500))
    put("ಒಂದು ಸಾವಿರ", BigDecimal(1_000))
    put("ಐದು ಸಾವಿರ", BigDecimal(5_000))
    put("ಹತ್ತು ಸಾವಿರ", BigDecimal(10_000))
    put("ಇಪ್ಪತ್ತು ಸಾವಿರ", BigDecimal(20_000))
    put("ಇಪ್ಪತ್ತೈದು ಸಾವಿರ", BigDecimal(25_000))
    put("ಮೂವತ್ತು ಸಾವಿರ", BigDecimal(30_000))
    put("ನಲವತ್ತು ಸಾವಿರ", BigDecimal(40_000))
    put("ಐವತ್ತು ಸಾವಿರ", BigDecimal(50_000))
    put("ಎಪ್ಪತ್ತೈದು ಸಾವಿರ", BigDecimal(75_000))
    put("ಒಂದು ಲಕ್ಷ", BigDecimal(100_000))
    put("ಒಂದೂವರೆ ಲಕ್ಷ", BigDecimal(150_000))
    put("ಎರಡು ಲಕ್ಷ", BigDecimal(200_000))
}

private val englishSmallNumbers = mapOf(
    "zero" to 0, "one" to 1, "two" to 2, "three" to 3, "four" to 4, "five" to 5,
    "six" to 6, "seven" to 7, "eight" to 8, "nine" to 9, "ten" to 10,
    "eleven" to 11, "twelve" to 12, "thirteen" to 13, "fourteen" to 14, "fifteen" to 15,
    "sixteen" to 16, "seventeen" to 17, "eighteen" to 18, "nineteen" to 19,
    "twenty" to 20, "thirty" to 30, "forty" to 40, "fifty" to 50,
    "sixty" to 60, "seventy" to 70, "eighty" to 80, "ninety" to 90,
)
private val englishScales = mapOf(
    "hundred" to BigDecimal(100),
    "thousand" to BigDecimal(1_000),
    "lakh" to BigDecimal(100_000),
    "lakhs" to BigDecimal(100_000),
)

internal fun parseNumberText(raw: String): String {
    val cleaned = digits(raw).trim().replace(",", "")
    if (Regex("""[0-9]+(?:\.[0-9]+)?""").matches(cleaned)) return cleaned
    kannadaMultiples[cleaned]?.let { return it.stripTrailingZeros().toPlainString() }

    val tokens = cleaned.lowercase()
        .replace("-", " ")
        .split(Regex("\\s+"))
        .filter { it.isNotBlank() && it != "and" && it != "a" && it != "an" }
    if (tokens.isEmpty()) return cleaned

    // Handle simple Kannada compound "<number> ಸಾವಿರ / ಲಕ್ಷ"
    if (tokens.size == 2) {
        val base = kannadaMultiples[tokens[0]]
        val scale = when (tokens[1]) {
            "ಸಾವಿರ" -> BigDecimal(1_000)
            "ಲಕ್ಷ" -> BigDecimal(100_000)
            "ನೂರು" -> BigDecimal(100)
            else -> null
        }
        if (base != null && scale != null) {
            return base.multiply(scale).stripTrailingZeros().toPlainString()
        }
    }

    if (tokens == listOf("half")) return "0.5"
    if (tokens.size >= 2 && tokens.takeLast(2) == listOf("and", "half")) {
        // unreachable since 'and' stripped above; handled below
    }
    var total = BigDecimal.ZERO
    var current = BigDecimal.ZERO
    var matched = false
    for (token in tokens) {
        when {
            token == "half" -> {
                current = current.add(BigDecimal("0.5"))
                matched = true
            }
            token == "quarter" -> {
                current = current.add(BigDecimal("0.25"))
                matched = true
            }
            englishSmallNumbers.containsKey(token) -> {
                current = current.add(BigDecimal(englishSmallNumbers.getValue(token)))
                matched = true
            }
            englishScales.containsKey(token) -> {
                val scale = englishScales.getValue(token)
                val base = if (current.signum() == 0) BigDecimal.ONE else current
                if (scale >= BigDecimal(1_000)) {
                    total = total.add(base.multiply(scale))
                    current = BigDecimal.ZERO
                } else {
                    current = base.multiply(scale)
                }
                matched = true
            }
            Regex("""[0-9]+(?:\.[0-9]+)?""").matches(token) -> {
                current = current.add(BigDecimal(token))
                matched = true
            }
            else -> return cleaned
        }
    }
    return if (matched) total.add(current).stripTrailingZeros().toPlainString() else cleaned
}

internal fun integerKannadaWords(number: Long): String {
    if (number < 0) return number.toString()
    if (number < 20) return kannadaTeens[number.toInt()]
    if (number < 100) {
        val t = (number / 10).toInt()
        val u = (number % 10).toInt()
        return if (u == 0) kannadaTens.getValue(t * 10)
        else kannadaCompoundTens.getValue(t) + kannadaTensSuffix.getValue(u)
    }
    if (number < 1_000) {
        val h = number / 100
        val rem = number % 100
        val prefix = if (h == 1L) "ನೂರು" else "${integerKannadaWords(h)} ನೂರು"
        return if (rem == 0L) prefix else "$prefix ${integerKannadaWords(rem)}"
    }
    if (number < 100_000) {
        val k = number / 1_000
        val rem = number % 1_000
        val prefix = "${integerKannadaWords(k)} ಸಾವಿರ"
        return if (rem == 0L) prefix else "$prefix ${integerKannadaWords(rem)}"
    }
    if (number < 10_000_000) {
        val lakh = number / 100_000
        val rem = number % 100_000
        val prefix = "${integerKannadaWords(lakh)} ಲಕ್ಷ"
        return if (rem == 0L) prefix else "$prefix ${integerKannadaWords(rem)}"
    }
    return number.toString()
}

internal fun numberToKannadaSpeech(value: String): String {
    val dec = value.toBigDecimalOrNull() ?: return value
    val normalized = dec.stripTrailingZeros()
    if (normalized.scale() <= 0) {
        return integerKannadaWords(normalized.toLong())
    }
    val whole = normalized.toBigInteger().toInt()
    val frac = normalized.subtract(BigDecimal(whole))
    if (frac.compareTo(BigDecimal("0.5")) == 0 && whole in 0..9) {
        return kannadaHalves.getValue(whole)
    }
    val parts = normalized.toPlainString().split('.')
    val fracDigits = parts[1].map { digitWords[it - '0'] }.joinToString(" ")
    return "${integerKannadaWords(parts[0].toLong())} ದಶಾಂಶ $fracDigits"
}

fun voiceDecision(value: String): Boolean? =
    when (value.trim().trimEnd('.', '!', '?', '।')) {
        "ಹೌದು", "ಸರಿ", "ಸರಿಯಾಗಿದೆ", "ಹೌದು ಸರಿ", "yes", "confirm" -> true
        "ಇಲ್ಲ", "ತಪ್ಪು", "ಬದಲಾಯಿಸಿ", "ತಿದ್ದು", "ಬೇಡ", "no", "incorrect" -> false
        else -> null
    }

data class PreparedResult(val value: String, val unitHint: String? = null)

class Field(val key: String, private val rule: JSONObject) {
    val label = rule.getString("title")
    val prompt = rule.getString("x-question-kn")
    val kind = rule.getString("x-extractor")
    val type = rule.getString("type")
    val choices = rule.strings("enum")
    val unit = rule.optString("x-unit-field")
    val sensitive = kind == "survey"
    private val aliases = rule.optJSONObject("x-aliases") ?: JSONObject()
    val displayAliases: Map<String, List<String>> = aliases.keys().asSequence().associateWith { aliases.strings(it) }
    private val words = aliases.keys().asSequence().flatMap { canonical ->
        (aliases.strings(canonical) + canonical).map { it.lowercase() to canonical }
    }.toMap()

    fun display(s: String): String =
        if (sensitive) "••••" + s.takeLast(2).takeIf { s.length > 2 }.orEmpty() else s

    fun readback(s: String): String {
        val value = aliases.strings(s).firstOrNull { it.any { c -> c in 'ಅ'..'ೌ' } } ?: when (kind) {
            "survey", "date" -> s.map {
                when (it) {
                    in '0'..'9' -> digitWords[it - '0']
                    '/' -> "ಸ್ಲ್ಯಾಶ್"
                    '-' -> "ಡ್ಯಾಶ್"
                    else -> it.toString()
                }
            }.joinToString(" ")
            "currency" -> "${numberToKannadaSpeech(s)} ರೂಪಾಯಿ"
            "number" -> numberToKannadaSpeech(s)
            else -> s
        }
        return "ನೀವು ಹೇಳಿದ್ದು $value. ಇದು ಸರಿಯೇ?"
    }

    fun prepareWithHint(input: String, unitAliases: Map<String, List<String>> = emptyMap(), romanize: (String) -> String): PreparedResult {
        var value = digits(input.trim()).trimEnd('.', '?', '!', '।').trim()
        if (kind != "survey") {
            value = value.replace(Regex("\\s+"), " ")
        }
        rule.strings("x-prefixes").sortedByDescending { it.length }.firstOrNull {
            value.startsWith("$it ", true) || value.equals(it, true)
        }?.let { value = value.drop(it.length).trim() }
        rule.strings("x-suffixes").sortedByDescending { it.length }.firstOrNull {
            value.endsWith(" $it", true)
        }?.let { value = value.dropLast(it.length).trim() }

        words[value.lowercase()]?.let { return PreparedResult(it) }

        if (kind == "name" || kind == "address") {
            return PreparedResult(romanize(value))
        }
        if (kind == "survey" && value.any { it in 'ಀ'..'೿' }) {
            val joined = value.split(" ").filter { it.isNotEmpty() }.joinToString("") { word ->
                when (word) {
                    "ಸ್ಲ್ಯಾಶ್", "slash" -> "/"
                    "ಡ್ಯಾಶ್", "dash", "hyphen" -> "-"
                    "ಶೂನ್ಯ", "zero" -> "0"
                    in digitWords -> digitWords.indexOf(word).toString()
                    else -> word
                }
            }
            return PreparedResult(joined)
        }
        if (kind == "date") {
            val match = Regex("""([0-9]{4})[-/ ]([0-9]{1,2})[-/ ]([0-9]{1,2})""").matchEntire(value)
            if (match != null) {
                val (y, m, d) = match.destructured
                return PreparedResult("$y-${m.padStart(2, '0')}-${d.padStart(2, '0')}")
            }
            return PreparedResult(value.replace('/', '-').replace(' ', '-'))
        }
        if (kind == "number" || kind == "currency") {
            var unitHint: String? = null
            if (kind == "currency") {
                value = value.removePrefix("₹")
                    .replace(Regex("(?i)\\b(indian\\s+rupees|rupees|rupee|inr|rs\\.?)\\b"), " ")
                    .replace("ರೂಪಾಯಿಗಳು", " ")
                    .replace("ರೂಪಾಯಿ", " ")
                    .replace("ರೂ.", " ")
                    .replace("ರೂ", " ")
                    .replace(Regex("\\s+"), " ")
                    .trim()
            } else if (unit.isNotBlank() && unitAliases.isNotEmpty()) {
                val pairs = unitAliases.flatMap { (canonical, phrases) ->
                    (phrases + canonical).map { it to canonical }
                }.sortedByDescending { it.first.length }
                for ((phrase, canonical) in pairs) {
                    val escaped = Regex.escape(phrase)
                    val suffixMatch = Regex("(?:\\s+|^)$escaped$", RegexOption.IGNORE_CASE).find(value)
                    if (suffixMatch != null) {
                        unitHint = canonical
                        value = value.removeRange(suffixMatch.range).trim()
                        break
                    }
                    // Handle attached numbers like "2.5acres"
                    val attachedMatch = Regex("(?<=[0-9])$escaped$", RegexOption.IGNORE_CASE).find(value)
                    if (attachedMatch != null) {
                        unitHint = canonical
                        value = value.removeRange(attachedMatch.range).trim()
                        break
                    }
                }
            }
            return PreparedResult(parseNumberText(value), unitHint)
        }
        return PreparedResult(value)
    }

    fun prepare(input: String, romanize: (String) -> String): String =
        prepareWithHint(input, emptyMap(), romanize).value

    fun valid(s: String): Boolean {
        if (s.isBlank() || s != s.trim() || s.any(Char::isISOControl)) return false
        if (type == "string") {
            if (s.length !in rule.optInt("minLength", 1)..rule.optInt("maxLength", 250)) return false
            if (choices.isNotEmpty() && s !in choices) return false
            if (rule.has("pattern") && !Regex(rule.getString("pattern")).matches(s)) return false
            return when (kind) {
                "date" -> runCatching {
                    !LocalDate.parse(s).isAfter(LocalDate.now()) && !s.startsWith("0000")
                }.getOrDefault(false)
                "name" -> Regex("[A-Za-z]+(?:[-'’][A-Za-z]+)*\\.?(?: [A-Za-z]+(?:[-'’][A-Za-z]+)*\\.?)*").matches(s)
                "address", "text" -> s.all { it in ' '..'~' } && s.any(Char::isLetter) &&
                    (kind != "address" || Regex("[a-zA-Z0-9 ,./#'()-]+").matches(s))
                else -> true
            }
        }
        if (!Regex("[0-9]{1,15}(?:\\.[0-9]{1,4})?").matches(s)) return false
        if (type == "integer" && '.' in s) return false
        val n = BigDecimal(s)
        fun limit(k: String) = BigDecimal(rule.get(k).toString())
        return (!rule.has("minimum") || n >= limit("minimum")) &&
            (!rule.has("maximum") || n <= limit("maximum")) &&
            (!rule.has("exclusiveMinimum") || n > limit("exclusiveMinimum")) &&
            (!rule.has("multipleOf") || n.remainder(limit("multipleOf")).signum() == 0)
    }

    fun typed(s: String): Any = when (type) {
        "integer" -> s.toLong()
        "number" -> BigDecimal(s)
        else -> s
    }
}

class Form(schema: JSONObject) {
    val id = schema.getString("x-template-id")
    val version = schema.getInt("x-version")
    val title = schema.getString("title")
    val fields = schema.strings("x-question-order").map {
        Field(it, schema.getJSONObject("properties").getJSONObject(it))
    }
    private val fieldMap = fields.associateBy { it.key }
    val key = "$id.v$version"

    fun field(id: String): Field? = fieldMap[id]

    fun payload(uuid: String, values: Map<String, String>, flags: Set<String>, finalConfirmed: Boolean): String {
        require(finalConfirmed && values.size == fields.size && values.keys.containsAll(flags))
        val typed = JSONObject()
        fields.forEach {
            val s = values.getValue(it.key)
            require(it.valid(s))
            typed.put(it.key, it.typed(s))
        }
        return JSONObject().put("submission_id", uuid).put("template_id", id)
            .put("template_version", version).put("fields", typed)
            .put("confirmed_fields", JSONArray(values.keys.toList()))
            .put("review_flags", JSONArray(flags.toList()))
            .put("final_confirmed", true).toString()
    }

    companion object {
        fun sampleKannadaFor(fieldKey: String): List<String> = when (fieldKey) {
            "applicant_name" -> listOf("ನನ್ನ ಹೆಸರು ನೀಲಾ", "ರಮೇಶ್ ಕುಮಾರ್")
            "age" -> listOf("ಮೂವತ್ತನಾಲ್ಕು ವರ್ಷ", "೪೨ ವರ್ಷ")
            "village" -> listOf("ಶಿವಪುರ ಗ್ರಾಮ", "ಮಂಡ್ಯಪುರ")
            "district" -> listOf("ಮಂಡ್ಯ ಜಿಲ್ಲೆ", "ಮೈಸೂರು")
            "survey_number" -> listOf("೦೦೭/೦೨A", "ಸೊನ್ನೆ ಸೊನ್ನೆ ಏಳು ಸ್ಲ್ಯಾಶ್ ಎರಡು")
            "land_area" -> listOf("ಎರಡೂವರೆ ಎಕರೆ", "೩.೫ ಹೆಕ್ಟೇರ್")
            "land_unit" -> listOf("ಎಕರೆ", "ಹೆಕ್ಟೇರ್")
            "crop_type" -> listOf("ಭತ್ತ", "ರಾಗಿ")
            "requested_loan_amount" -> listOf("ಇಪ್ಪತ್ತೈದು ಸಾವಿರ ರೂಪಾಯಿ", "ಐವತ್ತು ಸಾವಿರ ರೂಪಾಯಿ")
            "loan_purpose" -> listOf("ಬೀಜ ಖರೀದಿಸಲು", "ಗೊಬ್ಬರ ಖರೀದಿಸಲು")
            "date_of_birth" -> listOf("೧೯೯೨/೦೪/೧೯")
            "address" -> listOf("೦೭ ಡೆಮೊ ಬೀದಿ")
            "account_type" -> listOf("ಉಳಿತಾಯ ಖಾತೆ", "ಚಾಲ್ತಿ ಖಾತೆ")
            "season" -> listOf("ಮುಂಗಾರು", "ಹಿಂಗಾರು")
            "sowing_date" -> listOf("೨೦೨೬/೦೬/೧೫")
            "insured_amount" -> listOf("ಮೂವತ್ತು ಸಾವಿರ ರೂಪಾಯಿ")
            else -> emptyList()
        }
    }
}
