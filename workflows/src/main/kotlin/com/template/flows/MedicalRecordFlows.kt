package com.template.flows

import co.paralleluniverse.fibers.Suspendable
import com.template.contracts.MedicalRecordContract
import com.template.states.MedicalRecordState
import com.template.states.RecordStatus
import net.corda.core.contracts.Command
import net.corda.core.flows.FinalityFlow
import net.corda.core.flows.FlowLogic
import net.corda.core.flows.StartableByRPC
import net.corda.core.transactions.SignedTransaction
import net.corda.core.transactions.TransactionBuilder

@StartableByRPC
class RegisterMedicalRecordFlow(
    private val caseId: String,
    private val artifactId: String,
    private val documentHash: String,
    private val documentType: String,
    private val offChainRef: String
) : FlowLogic<SignedTransaction>() {

    @Suspendable
    override fun call(): SignedTransaction {
        val notary = serviceHub.networkMapCache.notaryIdentities.first()
        val me = ourIdentity

        val state = MedicalRecordState(
            caseId = caseId,
            artifactId = artifactId,
            documentHash = documentHash,
            documentType = documentType,
            createdAt = serviceHub.clock.instant(),
            owner = me,
            status = RecordStatus.REGISTERED,
            offChainRef = offChainRef
        )

        val builder = TransactionBuilder(notary)
            .addOutputState(state, MedicalRecordContract.ID)
            .addCommand(Command(MedicalRecordContract.Commands.Register(), me.owningKey))

        builder.verify(serviceHub)
        val signedTx = serviceHub.signInitialTransaction(builder)
        return subFlow(FinalityFlow(signedTx, emptyList()))
    }
}
