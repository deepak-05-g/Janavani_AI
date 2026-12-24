package org.janavani

import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.junit4.createEmptyComposeRule
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollTo
import androidx.compose.ui.test.performTextReplacement
import androidx.test.core.app.ActivityScenario
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class FormWorkflowUiTest {
    @get:Rule
    val rule = createEmptyComposeRule()

    @Before
    fun clearVault() {
        Vault.resetStorage(ApplicationProvider.getApplicationContext())
    }

    private fun answerAndConfirm(answer: String) {
        rule.onNodeWithTag("field_input").performScrollTo().performTextReplacement(answer)
        rule.onNodeWithTag("propose_button").performScrollTo().performClick()
        rule.waitUntil(timeoutMillis = 5_000) {
            runCatching { rule.onNodeWithTag("confirm_field_button").assertExists() }.isSuccess
        }
        rule.onNodeWithTag("confirm_field_button").performScrollTo().performClick()
    }

    @Test
    fun completeAndQueueBankAccountFormOffline() {
        ActivityScenario.launch(MainActivity::class.java).use {
            rule.waitUntil(timeoutMillis = 10_000) {
                runCatching { rule.onNodeWithTag("open_form_bank_account").assertExists() }.isSuccess
            }
            rule.onNodeWithTag("open_form_bank_account").performScrollTo().performClick()

            listOf(
                "ನನ್ನ ಹೆಸರು ನೀಲಾ",
                "೧೯೯೨/೦೪/೧೯",
                "೦೭ ಡೆಮೊ ಬೀದಿ",
                "ಶಿವಪುರ ಗ್ರಾಮ",
                "ಮಂಡ್ಯ ಜಿಲ್ಲೆ",
                "ಉಳಿತಾಯ ಖಾತೆ",
            ).forEach(::answerAndConfirm)

            rule.onNodeWithTag("queue_submit_button").performScrollTo().assertIsDisplayed().performClick()
            rule.onNodeWithTag("confirm_queue_dialog_button").performClick()
            rule.waitUntil(timeoutMillis = 5_000) {
                runCatching { rule.onNodeWithText("Queued: 1").assertExists() }.isSuccess
            }
        }
    }

    @Test
    fun editConfirmedFieldAndRecoverDraftAcrossAppRestart() {
        ActivityScenario.launch(MainActivity::class.java).use {
            rule.waitUntil(timeoutMillis = 10_000) {
                runCatching { rule.onNodeWithTag("open_form_agricultural_loan").assertExists() }.isSuccess
            }
            rule.onNodeWithTag("open_form_agricultural_loan").performScrollTo().performClick()
            answerAndConfirm("ನನ್ನ ಹೆಸರು ನೀಲಾ")
            answerAndConfirm("34")

            // Edit previously confirmed age field and confirm corrected value
            rule.onNodeWithTag("edit_age").performScrollTo().performClick()
            answerAndConfirm("35")
            rule.waitUntil(timeoutMillis = 5_000) {
                runCatching { rule.onNodeWithText("35").assertExists() }.isSuccess
            }
        }

        // Simulate app restart and verify encrypted draft recovers
        ActivityScenario.launch(MainActivity::class.java).use {
            rule.waitUntil(timeoutMillis = 10_000) {
                runCatching { rule.onNodeWithText("Resume Draft (2/10)").assertExists() }.isSuccess
            }
            rule.onNodeWithTag("open_form_agricultural_loan").performScrollTo().performClick()
            rule.waitUntil(timeoutMillis = 5_000) {
                runCatching {
                    rule.onNodeWithTag("edit_applicant_name").assertExists()
                    rule.onNodeWithTag("edit_age").assertExists()
                    rule.onNodeWithText("35").assertExists()
                }.isSuccess
            }
        }
    }

    @Test
    fun completeAgriculturalInsuranceFormOffline() {
        ActivityScenario.launch(MainActivity::class.java).use {
            rule.waitUntil(timeoutMillis = 10_000) {
                runCatching { rule.onNodeWithTag("open_form_agricultural_insurance").assertExists() }.isSuccess
            }
            rule.onNodeWithTag("open_form_agricultural_insurance").performScrollTo().performClick()

            listOf(
                "ನನ್ನ ಹೆಸರು ನೀಲಾ",
                "34",
                "ಶಿವಪುರ ಗ್ರಾಮ",
                "ಮಂಡ್ಯ ಜಿಲ್ಲೆ",
                "೦೦೭/೦೨A",
                "2.5",
                "acres",
                "ಭತ್ತ",
                "ಮುಂಗಾರು",
                "೨೦೨೬/೦೬/೧೫",
                "30000",
            ).forEach(::answerAndConfirm)

            rule.onNodeWithTag("queue_submit_button").performScrollTo().assertIsDisplayed().performClick()
            rule.onNodeWithTag("confirm_queue_dialog_button").performClick()
            rule.waitUntil(timeoutMillis = 5_000) {
                runCatching { rule.onNodeWithText("Queued: 1").assertExists() }.isSuccess
            }
        }
    }
}
