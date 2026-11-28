package com.template.webserver

import com.template.flows.RegisterMedicalRecordFlow
import net.corda.core.messaging.startFlow
import org.springframework.http.ResponseEntity
import org.springframework.web.bind.annotation.GetMapping
import org.springframework.web.bind.annotation.PostMapping
import org.springframework.web.bind.annotation.RequestBody
import org.springframework.web.bind.annotation.RequestMapping
import org.springframework.web.bind.annotation.RequestParam
import org.springframework.web.bind.annotation.RestController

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
