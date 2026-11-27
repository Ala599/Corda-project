package com.template.states

import com.template.contracts.MedicalRecordContract
import net.corda.core.contracts.BelongsToContract
import net.corda.core.contracts.LinearState
import net.corda.core.contracts.UniqueIdentifier
import net.corda.core.identity.AbstractParty
import net.corda.core.identity.Party
import net.corda.core.serialization.CordaSerializable
import java.time.Instant

@CordaSerializable
enum class RecordStatus { REGISTERED, UPDATED, REVOKED }

@BelongsToContract(MedicalRecordContract::class)
data class MedicalRecordState(
    val caseId: String,
    val artifactId: String,
    val documentHash: String,
    val documentType: String,
    val createdAt: Instant,
    val owner: Party,
    val status: RecordStatus,
    val offChainRef: String,
    override val linearId: UniqueIdentifier = UniqueIdentifier(),
    override val participants: List<AbstractParty> = listOf(owner)
) : LinearState
