package com.template.webserver

import org.springframework.web.bind.annotation.GetMapping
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
}
