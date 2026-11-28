package com.template.contracts

import com.template.states.MedicalRecordState
import com.template.states.RecordStatus
import net.corda.core.identity.CordaX500Name
import net.corda.testing.core.TestIdentity
import net.corda.testing.node.MockServices
import net.corda.testing.node.ledger
import org.junit.Test
import java.time.Instant

class MedicalRecordContractTests {
    private val ledgerServices = MockServices(listOf("com.template"))
    private val hospital = TestIdentity(CordaX500Name("Hospital", "Tunis", "TN"))
    private val lab = TestIdentity(CordaX500Name("Lab", "Tunis", "TN"))

    private val validHash = "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08"

    // A new state each call, so two states never share the same linearId
    private fun state(
        caseId: String = "CASE-001",
        hash: String = validHash,
        status: RecordStatus = RecordStatus.REGISTERED
    ) = MedicalRecordState(
        caseId = caseId,
        artifactId = "ART-001",
        documentHash = hash,
        documentType = "lab_report",
        createdAt = Instant.now(),
        owner = hospital.party,
        status = status,
        offChainRef = "storage/test.json"
    )

    private val register = MedicalRecordContract.Commands.Register()

    @Test
    fun validRegistrationVerifies() {
        ledgerServices.ledger {
            transaction {
                output(MedicalRecordContract.ID, state())
                command(hospital.publicKey, register)
                verifies()
            }
        }
    }

    @Test
    fun hashTooShortIsRejected() {
        ledgerServices.ledger {
            transaction {
                output(MedicalRecordContract.ID, state(hash = "abc123"))
                command(hospital.publicKey, register)
                `fails with`("Document hash must be 64 hexadecimal characters")
            }
        }
    }

    @Test
    fun hashWithNonHexCharactersIsRejected() {
        ledgerServices.ledger {
            transaction {
                output(MedicalRecordContract.ID, state(hash = "z".repeat(64)))
                command(hospital.publicKey, register)
                `fails with`("Document hash must be 64 hexadecimal characters")
            }
        }
    }

    @Test
    fun emptyCaseIdIsRejected() {
        ledgerServices.ledger {
            transaction {
                output(MedicalRecordContract.ID, state(caseId = ""))
                command(hospital.publicKey, register)
                `fails with`("Case ID must not be empty")
            }
        }
    }

    @Test
    fun wrongInitialStatusIsRejected() {
        ledgerServices.ledger {
            transaction {
                output(MedicalRecordContract.ID, state(status = RecordStatus.UPDATED))
                command(hospital.publicKey, register)
                `fails with`("Initial status must be REGISTERED")
            }
        }
    }

    @Test
    fun missingOwnerSignatureIsRejected() {
        ledgerServices.ledger {
            transaction {
                output(MedicalRecordContract.ID, state())
                command(lab.publicKey, register) // signed by the lab, not by the owner
                `fails with`("The owner must sign the transaction")
            }
        }
    }

    @Test
    fun inputStateIsRejected() {
        ledgerServices.ledger {
            transaction {
                input(MedicalRecordContract.ID, state())
                output(MedicalRecordContract.ID, state())
                command(hospital.publicKey, register)
                `fails with`("No input states")
            }
        }
    }

    @Test
    fun twoOutputStatesAreRejected() {
        ledgerServices.ledger {
            transaction {
                output(MedicalRecordContract.ID, state())
                output(MedicalRecordContract.ID, state(caseId = "CASE-002"))
                command(hospital.publicKey, register)
                `fails with`("Exactly one output state")
            }
        }
    }
}
