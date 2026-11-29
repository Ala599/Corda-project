package com.template.webserver

import com.template.flows.RegisterMedicalRecordFlow
import net.corda.core.messaging.startFlow
import org.springframework.http.ResponseEntity
import org.springframework.web.bind.annotation.GetMapping
import org.springframework.web.bind.annotation.PathVariable
import org.springframework.web.bind.annotation.PostMapping
import org.springframework.web.bind.annotation.RequestBody
import org.springframework.web.bind.annotation.RequestMapping
import org.springframework.web.bind.annotation.RequestParam
import org.springframework.web.bind.annotation.RestController
import com.template.states.MedicalRecordState

@RestController
@RequestMapping("/")
class Controller(
    private val rpc: NodeRPCConnection,
    private val listener: CordaEventListener
) {

    @GetMapping("/health")
    fun health(): Map<String, Any> = mapOf(
        "status" to "ok",
        "node" to rpc.proxy.nodeInfo().legalIdentities.first().name.toString()
    )

    @GetMapping("/events")
    fun events(@RequestParam("after", defaultValue = "0") after: Long): List<Map<String, Any?>> =
        listener.eventsAfter(after)

    @GetMapping("/records/{corda_tx_id}")
    fun record(@PathVariable("corda_tx_id") txId: String): ResponseEntity<Any> {
        if (!txId.matches(Regex("^[0-9A-Fa-f]+$"))) {
            return ResponseEntity.badRequest().body(mapOf("error" to "Invalid Corda transaction identifier"))
        }

        val match = rpc.proxy.vaultQuery(MedicalRecordState::class.java).states
            .firstOrNull { it.ref.txhash.toString().equals(txId, ignoreCase = true) }
            ?: return ResponseEntity.notFound().build()

        val state = match.state.data
        return ResponseEntity.ok(mapOf(
            "case_id" to state.caseId,
            "artifact_id" to state.artifactId,
            "document_hash" to state.documentHash,
            "document_type" to state.documentType,
            "status" to state.status.name,
            "off_chain_ref" to state.offChainRef,
            "corda_tx_id" to match.ref.txhash.toString(),
            "timestamp" to state.createdAt.toString()
        ))
    }

    @PostMapping("/records")
    fun register(@RequestBody body: Map<String, String>): ResponseEntity<Any> {
        val required = listOf("case_id", "artifact_id", "document_hash", "document_type", "off_chain_ref")
        val missing = required.filter { body[it].isNullOrBlank() }
        if (missing.isNotEmpty()) {
            return ResponseEntity.badRequest().body(mapOf("error" to "Missing fields: $missing"))
        }
        return try {
            val tx = rpc.proxy.startFlow(
                ::RegisterMedicalRecordFlow,
                body.getValue("case_id"),
                body.getValue("artifact_id"),
                body.getValue("document_hash"),
                body.getValue("document_type"),
                body.getValue("off_chain_ref")
            ).returnValue.get()
            ResponseEntity.ok(mapOf("status" to "REGISTERED", "corda_tx_id" to tx.id.toString()))
        } catch (e: Exception) {
            ResponseEntity.badRequest().body(mapOf("error" to (e.cause?.message ?: e.message ?: "Unknown error")))
        }
    }
}
