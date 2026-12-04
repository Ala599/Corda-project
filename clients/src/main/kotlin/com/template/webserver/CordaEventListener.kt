package com.template.webserver

import com.template.states.MedicalRecordState
import jakarta.annotation.PostConstruct
import net.corda.core.contracts.StateAndRef
import net.corda.core.messaging.vaultTrackBy
import org.slf4j.LoggerFactory
import org.springframework.stereotype.Component
import java.util.concurrent.CopyOnWriteArrayList

@Component
class CordaEventListener(rpc: NodeRPCConnection) {

    companion object {
        private val logger = LoggerFactory.getLogger(CordaEventListener::class.java)
    }

    private val proxy = rpc.proxy
    private val events = CopyOnWriteArrayList<Map<String, Any?>>()

    @PostConstruct
    fun start() {
        val feed = proxy.vaultTrackBy<MedicalRecordState>()

        // 1) Records already in the vault, oldest first
        feed.snapshot.states
            .zip(feed.snapshot.statesMetadata)
            .sortedBy { it.second.recordedTime }
            .forEach { addEvent(it.first) }

        // 2) New records, as they arrive
        feed.updates.subscribe(
            { update -> update.produced.forEach { addEvent(it) } },
            { error -> logger.error("Vault feed error", error) }
        )
        logger.info("CordaEventListener started, {} existing event(s)", events.size)
    }

    @Synchronized
    private fun addEvent(stateAndRef: StateAndRef<MedicalRecordState>) {
        val s = stateAndRef.state.data
        events.add(linkedMapOf(
            "seq" to (events.size + 1).toLong(),
            "case_id" to s.caseId,
            "artifact_id" to s.artifactId,
            "document_hash" to s.documentHash,
            "document_type" to s.documentType,
            "corda_tx_id" to stateAndRef.ref.txhash.toString(),
            "event_type" to "RECORD_REGISTERED",
            "timestamp" to s.createdAt.toString(),
            "status" to s.status.name,
            "off_chain_ref" to s.offChainRef
        ))
        logger.info("Event #{} for case {}", events.size, s.caseId)
    }

    fun eventsAfter(after: Long): List<Map<String, Any?>> =
        events.filter { (it["seq"] as Long) > after }
}
