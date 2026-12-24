package org.janavani

import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

class FormsTest {
    private fun repoRoot(): File {
        val candidates = listOf(File(".."), File("../.."), File("../../.."))
        return candidates.first { File(it, "packages/contracts/forms").isDirectory }
    }

    private fun loadForm(id: String): Form {
        val file = File(repoRoot(), "packages/contracts/forms/$id.v1.schema.json")
        return Form(JSONObject(file.readText()))
    }

    @Test
    fun allThreeFixturesRoundTripThroughSchemas() {
        val samplesFile = File(repoRoot(), "fixtures/submissions.json")
        val samples = JSONArray(samplesFile.readText())
        assertEquals(3, samples.length())

        for (i in 0 until samples.length()) {
            val sample = samples.getJSONObject(i)
            val form = loadForm(sample.getString("template_id"))
            val fieldsObj = sample.getJSONObject("fields")
            val values = mutableMapOf<String, String>()
            for (field in form.fields) {
                val raw = fieldsObj.get(field.key).toString()
                val prepared = field.prepare(raw) { it }
                assertTrue("Expected valid ${field.key}=$prepared", field.valid(prepared))
                values[field.key] = prepared
            }
            val flags = sample.getJSONArray("review_flags").let { arr ->
                Set(arr.length()) { arr.getString(it) }
            }
            val payload = JSONObject(
                form.payload(
                    uuid = sample.getString("submission_id"),
                    values = values,
                    flags = flags,
                    finalConfirmed = true,
                )
            )
            assertEquals(sample.getString("template_id"), payload.getString("template_id"))
            assertEquals(true, payload.getBoolean("final_confirmed"))
            assertEquals(form.fields.size, payload.getJSONArray("confirmed_fields").length())
        }
    }

    @Test
    fun kannadaDigitsDatesSurveyAndUnitsNormalizeCorrectly() {
        val loan = loadForm("agricultural_loan")
        val bank = loadForm("bank_account")

        val dob = bank.field("date_of_birth")!!
        val preparedDob = dob.prepare("೨೦೦೦/೨/೨೯") { it }
        assertEquals("2000-02-29", preparedDob)
        assertTrue(dob.valid(preparedDob))
        assertFalse(dob.valid("2023-02-29"))
        assertFalse(dob.valid("2999-01-01"))

        val survey = loan.field("survey_number")!!
        assertEquals("007/02A", survey.prepare("೦೦೭/೦೨A") { it })
        assertEquals("007/2", survey.prepare("ಸೊನ್ನೆ ಸೊನ್ನೆ ಏಳು ಸ್ಲ್ಯಾಶ್ ಎರಡು") { it })
        assertEquals("••••2A", survey.display("007/02A"))

        val area = loan.field("land_area")!!
        val unitAliases = loan.field("land_unit")!!.displayAliases
        val preparedArea = area.prepareWithHint("ಎರಡೂವರೆ ಎಕರೆ", unitAliases) { it }
        assertEquals("2.5", preparedArea.value)
        assertEquals("acres", preparedArea.unitHint)
        assertTrue(area.readback("2.5").contains("ಎರಡೂವರೆ"))

        val amount = loan.field("requested_loan_amount")!!
        assertEquals("25000", amount.prepare("ಇಪ್ಪತ್ತೈದು ಸಾವಿರ ರೂಪಾಯಿ") { it })
        assertEquals("100000", amount.prepare("ಒಂದು ಲಕ್ಷ") { it })
        assertTrue(amount.readback("25000").contains("ಇಪ್ಪತ್ತೈದು ಸಾವಿರ"))
    }

    @Test
    fun voiceConfirmationRecognizesKannadaYesAndNoOnly() {
        assertEquals(true, voiceDecision("ಹೌದು"))
        assertEquals(true, voiceDecision("ಸರಿಯಾಗಿದೆ."))
        assertEquals(false, voiceDecision("ಬದಲಾಯಿಸಿ"))
        assertEquals(false, voiceDecision("ಇಲ್ಲ!"))
        assertNull(voiceDecision("maybe"))
    }

    private fun <T> Set(size: Int, init: (Int) -> T): Set<T> = buildSet {
        for (i in 0 until size) add(init(i))
    }
}
