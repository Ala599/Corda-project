package com.template.contracts

import com.template.states.MedicalRecordState
import com.template.states.RecordStatus
import net.corda.core.contracts.CommandData
import net.corda.core.contracts.Contract
import net.corda.core.contracts.requireSingleCommand
import net.corda.core.contracts.requireThat
import net.corda.core.transactions.LedgerTransaction

class MedicalRecordContract : Contract {
    companion object {
        const val ID = "com.template.contracts.MedicalRecordContract"
        private val SHA256_HEX = Regex("^[0-9a-fA-F]{64}$")
    }

    interface Commands : CommandData {
        class Register : Commands
    }

    override fun verify(tx: LedgerTransaction) {
        val command = tx.commands.requireSingleCommand<Commands.Register>()
        requireThat {
            "No input states when registering a record" using tx.inputs.isEmpty()
            "Exactly one output state is expected" using (tx.outputs.size == 1)
            val out = tx.outputsOfType<MedicalRecordState>().single()
            "Case ID must not be empty" using out.caseId.isNotBlank()
            "Document hash must be 64 hexadecimal characters (SHA-256)" using SHA256_HEX.matches(out.documentHash)
            "Initial status must be REGISTERED" using (out.status == RecordStatus.REGISTERED)
            "The owner must sign the transaction" using command.signers.contains(out.owner.owningKey)
        }
    }
}
