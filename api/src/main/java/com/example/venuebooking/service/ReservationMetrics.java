package com.example.venuebooking.service;

import io.micrometer.core.instrument.Counter;
import io.micrometer.core.instrument.MeterRegistry;
import org.springframework.stereotype.Component;
import org.springframework.transaction.support.TransactionSynchronization;
import org.springframework.transaction.support.TransactionSynchronizationManager;

@Component
class ReservationMetrics {

    private final Counter created;
    private final Counter timeConflicts;
    private final Counter cancelled;

    ReservationMetrics(MeterRegistry registry) {
        created = Counter.builder("venue.reservation.creations")
                .description("Committed reservation creations")
                .register(registry);
        timeConflicts = Counter.builder("venue.reservation.conflicts")
                .description("Reservation requests rejected due to time overlap")
                .tag("reason", "time_conflict")
                .register(registry);
        cancelled = Counter.builder("venue.reservations.cancelled")
                .description("Committed transitions from ACTIVE to CANCELLED")
                .register(registry);
    }

    void recordCreationAfterCommit() {
        incrementAfterCommit(created);
    }

    void recordTimeConflict() {
        timeConflicts.increment();
    }

    void recordCancellationAfterCommit() {
        incrementAfterCommit(cancelled);
    }

    private static void incrementAfterCommit(Counter counter) {
        TransactionSynchronizationManager.registerSynchronization(new TransactionSynchronization() {
            @Override
            public void afterCommit() {
                counter.increment();
            }
        });
    }
}
