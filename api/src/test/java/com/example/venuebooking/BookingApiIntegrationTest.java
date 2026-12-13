package com.example.venuebooking;

import com.example.venuebooking.api.dto.CreateReservationRequest;
import com.example.venuebooking.service.ReservationService;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.node.ObjectNode;
import org.flywaydb.core.Flyway;
import org.flywaydb.core.api.MigrationVersion;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.actuate.observability.AutoConfigureObservability;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.web.client.TestRestTemplate;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.http.HttpEntity;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.transaction.support.TransactionTemplate;
import org.testcontainers.containers.PostgreSQLContainer;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;

import java.time.LocalDate;
import java.time.LocalTime;
import java.time.OffsetDateTime;
import java.time.ZoneId;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;
import java.util.TimeZone;
import java.util.stream.StreamSupport;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;

import static org.hamcrest.Matchers.hasItem;
import static org.hamcrest.Matchers.is;
import static org.hamcrest.Matchers.startsWith;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.header;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT)
@AutoConfigureMockMvc
@AutoConfigureObservability
@Testcontainers
class BookingApiIntegrationTest {

    private static final ZoneId BUSINESS_ZONE = ZoneId.of("Asia/Shanghai");

    static {
        System.setProperty("api.version", "1.44");
    }

    @Container
    static final PostgreSQLContainer<?> POSTGRES = new PostgreSQLContainer<>("postgres:16.15-bookworm")
            .withDatabaseName("venue_booking_test")
            .withUsername("venue_booking_test")
            .withPassword("venue_booking_test_password");

    @Autowired
    private MockMvc mockMvc;

    @Autowired
    private ObjectMapper objectMapper;

    @Autowired
    private JdbcTemplate jdbcTemplate;

    @Autowired
    private TestRestTemplate http;

    @Autowired
    private TransactionTemplate transactionTemplate;

    @Autowired
    private ReservationService reservationService;

    @DynamicPropertySource
    static void databaseProperties(DynamicPropertyRegistry registry) {
        registry.add("SPRING_DATASOURCE_URL", POSTGRES::getJdbcUrl);
        registry.add("SPRING_DATASOURCE_USERNAME", POSTGRES::getUsername);
        registry.add("SPRING_DATASOURCE_PASSWORD", POSTGRES::getPassword);
    }

    @BeforeEach
    void verifyContainer() {
        assertTrue(POSTGRES.isRunning());
    }

    @Test
    void prometheusMeasuresHttpRequestsAndCommittedReservationChanges() throws Exception {
        long venueId = createVenue(10, "09:00", "18:00");
        String marker = "lab3-private-label-check";
        String payload = reservationJson(venueId, futureDate(), "10:00", "11:00", 1, marker);
        String before = scrapeMetrics();

        CreateReservationRequest rolledBack = objectMapper.readValue(payload, CreateReservationRequest.class);
        transactionTemplate.executeWithoutResult(transaction -> {
            reservationService.create(rolledBack);
            transaction.setRollbackOnly();
        });
        assertEquals(metricValue(before, "venue_reservation_creations_total"),
                metricValue(scrapeMetrics(), "venue_reservation_creations_total"));

        HttpHeaders headers = new HttpHeaders();
        headers.setContentType(MediaType.APPLICATION_JSON);
        HttpEntity<String> request = new HttpEntity<>(payload, headers);
        ResponseEntity<JsonNode> created = http.postForEntity("/api/reservations", request, JsonNode.class);
        assertEquals(HttpStatus.CREATED, created.getStatusCode());
        long reservationId = created.getBody().get("id").asLong();

        ResponseEntity<JsonNode> conflict = http.postForEntity("/api/reservations", request, JsonNode.class);
        assertEquals(HttpStatus.CONFLICT, conflict.getStatusCode());
        assertEquals("TIME_CONFLICT", conflict.getBody().at("/error/code").asText());

        assertEquals(HttpStatus.OK, http.getForEntity(
                "/api/venues/{id}?check={marker}", JsonNode.class, venueId, marker).getStatusCode());
        assertEquals(HttpStatus.NOT_FOUND, http.getForEntity(
                "/api/reports/{jobId}", JsonNode.class, marker).getStatusCode());
        for (int attempt = 0; attempt < 2; attempt++) {
            ResponseEntity<JsonNode> cancelled = http.postForEntity(
                    "/api/reservations/{id}/cancel", null, JsonNode.class, reservationId);
            assertEquals(HttpStatus.OK, cancelled.getStatusCode());
            assertEquals("CANCELLED", cancelled.getBody().get("status").asText());
        }

        String after = scrapeMetrics();
        assertMetricIncrease(before, after, 1, "venue_reservation_creations_total");
        assertMetricIncrease(before, after, 1, "venue_reservation_conflicts_total", "reason=\"time_conflict\"");
        assertMetricIncrease(before, after, 1, "venue_reservations_cancelled_total");
        assertMetricIncrease(before, after, 1, "http_server_requests_seconds_count",
                "method=\"POST\"", "status=\"201\"", "uri=\"/api/reservations\"");
        assertMetricIncrease(before, after, 1, "http_server_requests_seconds_count",
                "method=\"POST\"", "status=\"409\"", "uri=\"/api/reservations\"");
        assertMetricIncrease(before, after, 2, "http_server_requests_seconds_count",
                "method=\"POST\"", "status=\"200\"", "uri=\"/api/reservations/{id}/cancel\"");
        assertMetricIncrease(before, after, 1, "http_server_requests_seconds_count",
                "method=\"GET\"", "status=\"404\"", "uri=\"/api/reports/{jobId}\"");
        assertMetricIncrease(before, after, 1, "http_server_requests_seconds_bucket",
                "method=\"GET\"", "status=\"200\"", "uri=\"/api/venues/{id}\"", "le=\"+Inf\"");
        assertTrue(metricValue(after, "http_server_requests_seconds_sum",
                "method=\"GET\"", "status=\"200\"", "uri=\"/api/venues/{id}\"") > 0);
        assertFalse(after.contains(marker));
        assertFalse(after.contains("uri=\"/api/venues/" + venueId + "\""));
        assertFalse(after.contains("uri=\"/api/reservations/" + reservationId + "/cancel\""));
    }

    private String scrapeMetrics() {
        ResponseEntity<String> response = http.getForEntity("/actuator/prometheus", String.class);
        assertEquals(HttpStatus.OK, response.getStatusCode());
        return response.getBody();
    }

    private static void assertMetricIncrease(String before, String after, double increase, String name, String... labels) {
        assertEquals(increase, metricValue(after, name, labels) - metricValue(before, name, labels), name);
    }

    private static double metricValue(String scrape, String name, String... labels) {
        return scrape.lines()
                .filter(line -> line.startsWith(name + "{") || line.startsWith(name + " "))
                .filter(line -> Arrays.stream(labels).allMatch(line::contains))
                .mapToDouble(line -> Double.parseDouble(line.substring(line.indexOf(' ') + 1)))
                .sum();
    }

    @Test
    void venueEndpointsValidateAndReturnLocation() throws Exception {
        mockMvc.perform(get("/api/venues"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$[*].status", hasItem("OPEN")))
                .andExpect(jsonPath("$[*].id").isArray());

        String body = """
                {
                  "name": "测试场地",
                  "location": "测试楼",
                  "capacity": 10,
                  "open_time": "08:00",
                  "close_time": "22:00"
                }
                """;
        mockMvc.perform(post("/api/venues")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(body))
                .andExpect(status().isCreated())
                .andExpect(header().string("Location", startsWith("/api/venues/")))
                .andExpect(jsonPath("$.status", is("OPEN")))
                .andExpect(jsonPath("$.open_time", is("08:00")))
                .andExpect(jsonPath("$.close_time", is("22:00")));

        mockMvc.perform(post("/api/venues")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(body.replace("\"capacity\": 10", "\"capacity\": 0")))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.error.code", is("VALIDATION_ERROR")))
                .andExpect(jsonPath("$.details[*].field", hasItem("capacity")));
    }

    @Test
    void localTimesMatchDatabaseValuesWhenJvmUsesUtc() throws Exception {
        TimeZone originalZone = TimeZone.getDefault();
        TimeZone.setDefault(TimeZone.getTimeZone("UTC"));
        try {
            String venues = mockMvc.perform(get("/api/venues"))
                    .andExpect(status().isOk())
                    .andReturn().getResponse().getContentAsString();
            JsonNode seededVenue = StreamSupport.stream(objectMapper.readTree(venues).spliterator(), false)
                    .filter(node -> "羽毛球馆 A".equals(node.get("name").asText()))
                    .findFirst().orElseThrow();
            assertEquals("08:00", seededVenue.get("open_time").asText());
            assertEquals("22:00", seededVenue.get("close_time").asText());

            long venueId = createVenue(10, "09:00", "18:00");
            mockMvc.perform(get("/api/venues/{id}", venueId))
                    .andExpect(status().isOk())
                    .andExpect(jsonPath("$.open_time", is("09:00")))
                    .andExpect(jsonPath("$.close_time", is("18:00")));
            assertEquals("09:00", jdbcTemplate.queryForObject(
                    "select to_char(open_time, 'HH24:MI') from venues where id = ?", String.class, venueId));
            assertEquals("18:00", jdbcTemplate.queryForObject(
                    "select to_char(close_time, 'HH24:MI') from venues where id = ?", String.class, venueId));

            String created = mockMvc.perform(post("/api/reservations")
                            .contentType(MediaType.APPLICATION_JSON)
                            .content(reservationJson(venueId, futureDate(), "10:00", "11:00", 2, "时区校验")))
                    .andExpect(status().isCreated())
                    .andReturn().getResponse().getContentAsString();
            JsonNode createdReservation = objectMapper.readTree(created);
            long reservationId = createdReservation.get("id").asLong();
            OffsetDateTime createdAt = OffsetDateTime.parse(createdReservation.get("created_at").asText());
            mockMvc.perform(get("/api/reservations/{id}", reservationId))
                    .andExpect(status().isOk())
                    .andExpect(jsonPath("$.start_time", is("10:00")))
                    .andExpect(jsonPath("$.end_time", is("11:00")));
            assertEquals("10:00", jdbcTemplate.queryForObject(
                    "select to_char(start_time, 'HH24:MI') from reservations where id = ?", String.class, reservationId));
            assertEquals("11:00", jdbcTemplate.queryForObject(
                    "select to_char(end_time, 'HH24:MI') from reservations where id = ?", String.class, reservationId));
            assertEquals(createdAt.toInstant(), jdbcTemplate.queryForObject(
                    "select created_at from reservations where id = ?", OffsetDateTime.class, reservationId).toInstant());

            String cancelled = mockMvc.perform(post("/api/reservations/{id}/cancel", reservationId))
                    .andExpect(status().isOk())
                    .andReturn().getResponse().getContentAsString();
            OffsetDateTime cancelledAt = OffsetDateTime.parse(
                    objectMapper.readTree(cancelled).get("cancelled_at").asText());
            assertEquals(cancelledAt.toInstant(), jdbcTemplate.queryForObject(
                    "select cancelled_at from reservations where id = ?", OffsetDateTime.class, reservationId).toInstant());
        } finally {
            TimeZone.setDefault(originalZone);
        }
    }

    @Test
    void reservationCanBeCancelledRepeatedlyAndRebooked() throws Exception {
        long venueId = createVenue(10, "09:00", "18:00");
        String date = futureDate();
        String request = reservationJson(venueId, date, "10:00", "11:00", 2, "活动");

        String created = mockMvc.perform(post("/api/reservations")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(request))
                .andExpect(status().isCreated())
                .andExpect(header().string("Location", startsWith("/api/reservations/")))
                .andExpect(jsonPath("$.status", is("ACTIVE")))
                .andExpect(jsonPath("$.cancelled_at").value((Object) null))
                .andReturn().getResponse().getContentAsString();
        long reservationId = objectMapper.readTree(created).get("id").asLong();

        String cancelled = mockMvc.perform(post("/api/reservations/{id}/cancel", reservationId))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.status", is("CANCELLED")))
                .andExpect(jsonPath("$.cancelled_at").isNotEmpty())
                .andReturn().getResponse().getContentAsString();
        String cancelledAt = objectMapper.readTree(cancelled).get("cancelled_at").asText();

        mockMvc.perform(post("/api/reservations/{id}/cancel", reservationId))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.status", is("CANCELLED")))
                .andExpect(jsonPath("$.cancelled_at", is(cancelledAt)));

        mockMvc.perform(post("/api/reservations")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(request))
                .andExpect(status().isCreated())
                .andExpect(jsonPath("$.status", is("ACTIVE")));

        mockMvc.perform(get("/api/reservations/{id}", reservationId))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.status", is("CANCELLED")));
    }

    @Test
    void startedAndEndedReservationsCannotBeCancelled() throws Exception {
        long venueId = createVenue(10, "00:00", "23:59");
        LocalDate today = LocalDate.now(BUSINESS_ZONE);
        long startedId = jdbcTemplate.queryForObject("""
                insert into reservations (venue_id, booked_by, reservation_date, start_time, end_time,
                    attendee_count, purpose, status)
                values (?, '测试小组', ?, '00:00', '23:59', 1, '取消边界', 'ACTIVE')
                returning id
                """, Long.class, venueId, today);
        long endedId = jdbcTemplate.queryForObject("""
                insert into reservations (venue_id, booked_by, reservation_date, start_time, end_time,
                    attendee_count, purpose, status)
                values (?, '测试小组', ?, '10:00', '11:00', 1, '取消边界', 'ACTIVE')
                returning id
                """, Long.class, venueId, today.minusDays(1));

        for (long reservationId : new long[] {startedId, endedId}) {
            mockMvc.perform(post("/api/reservations/{id}/cancel", reservationId))
                    .andExpect(status().isConflict())
                    .andExpect(jsonPath("$.error.code", is("CANCELLATION_CLOSED")));
            mockMvc.perform(get("/api/reservations/{id}", reservationId))
                    .andExpect(status().isOk())
                    .andExpect(jsonPath("$.status", is("ACTIVE")))
                    .andExpect(jsonPath("$.cancelled_at").value((Object) null));
        }
    }

    @Test
    void concurrentCancellationKeepsTheFirstCancellationTimestamp() throws Exception {
        long venueId = createVenue(10, "09:00", "18:00");
        String created = mockMvc.perform(post("/api/reservations")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(reservationJson(venueId, futureDate(), "10:00", "11:00", 1, "并发取消")))
                .andExpect(status().isCreated())
                .andReturn().getResponse().getContentAsString();
        long reservationId = objectMapper.readTree(created).get("id").asLong();

        int requestCount = 8;
        CountDownLatch ready = new CountDownLatch(requestCount);
        CountDownLatch start = new CountDownLatch(1);
        ExecutorService executor = Executors.newFixedThreadPool(requestCount);
        List<Future<String>> futures = new ArrayList<>();
        try {
            for (int i = 0; i < requestCount; i++) {
                futures.add(executor.submit(() -> {
                    ready.countDown();
                    start.await();
                    String response = mockMvc.perform(post("/api/reservations/{id}/cancel", reservationId))
                            .andExpect(status().isOk())
                            .andExpect(jsonPath("$.status", is("CANCELLED")))
                            .andReturn().getResponse().getContentAsString();
                    return objectMapper.readTree(response).get("cancelled_at").asText();
                }));
            }
            ready.await();
            start.countDown();
            List<String> timestamps = new ArrayList<>();
            for (Future<String> future : futures) {
                timestamps.add(future.get());
            }
            assertEquals(1L, timestamps.stream().distinct().count());
            mockMvc.perform(get("/api/reservations/{id}", reservationId))
                    .andExpect(status().isOk())
                    .andExpect(jsonPath("$.cancelled_at", is(timestamps.get(0))));
        } finally {
            executor.shutdownNow();
        }
    }

    @Test
    void reservationValidationConflictAndAdjacentIntervalsAreEnforced() throws Exception {
        long venueId = createVenue(3, "09:00", "18:00");
        String date = futureDate();
        String valid = reservationJson(venueId, date, "10:00", "11:00", 3, "活动");

        mockMvc.perform(post("/api/reservations")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(reservationJson(venueId, "2020-01-01", "10:00", "11:00", 1, "活动")))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.error.code", is("VALIDATION_ERROR")));

        mockMvc.perform(post("/api/reservations")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(reservationJson(venueId, date, "08:00", "09:00", 1, "活动")))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.error.code", is("VALIDATION_ERROR")));

        mockMvc.perform(post("/api/reservations")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(reservationJson(venueId, date, "10:30", "11:30", 1, "活动")))
                .andExpect(status().isCreated());

        mockMvc.perform(post("/api/reservations")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(valid))
                .andExpect(status().isConflict())
                .andExpect(jsonPath("$.error.code", is("TIME_CONFLICT")));

        mockMvc.perform(post("/api/reservations")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(reservationJson(venueId, date, "11:30", "12:00", 1, "相邻活动")))
                .andExpect(status().isCreated());

        mockMvc.perform(post("/api/reservations")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(reservationJson(999999999L, date, "13:00", "14:00", 1, "活动")))
                .andExpect(status().isNotFound())
                .andExpect(jsonPath("$.error.code", is("VENUE_NOT_FOUND")));
    }

    @Test
    void closedVenueAndMalformedRequestsReturnContractErrors() throws Exception {
        String venues = mockMvc.perform(get("/api/venues"))
                .andExpect(status().isOk())
                .andReturn().getResponse().getContentAsString();
        JsonNode closedVenue = StreamSupport.stream(objectMapper.readTree(venues).spliterator(), false)
                .filter(node -> "CLOSED".equals(node.get("status").asText()))
                .findFirst()
                .orElseThrow();

        mockMvc.perform(post("/api/reservations")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(reservationJson(closedVenue.get("id").asLong(), futureDate(), "10:00", "11:00", 1, "活动")))
                .andExpect(status().isConflict())
                .andExpect(jsonPath("$.error.code", is("VENUE_CLOSED")));

        mockMvc.perform(post("/api/reservations")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"venue_id\":1"))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.error.code", is("VALIDATION_ERROR")));

        mockMvc.perform(get("/api/venues/not-a-number"))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.error.code", is("VALIDATION_ERROR")));
    }

    @Test
    void invisibleOnlyRequiredTextIsRejected() throws Exception {
        for (String invisible : List.of("\u00A0", "\u200B")) {
            mockMvc.perform(post("/api/venues")
                            .contentType(MediaType.APPLICATION_JSON)
                            .content("{\"name\":\"" + invisible
                                    + "\",\"location\":\"测试楼\",\"capacity\":1,"
                                    + "\"open_time\":\"08:00\",\"close_time\":\"20:00\"}"))
                    .andExpect(status().isBadRequest())
                    .andExpect(jsonPath("$.details[*].field", hasItem("name")));
        }
        long venueId = createVenue(10, "09:00", "18:00");
        mockMvc.perform(post("/api/reservations")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(reservationJson(venueId, futureDate(), "10:00", "11:00", 1, "活动")
                                .replace("测试小组", "\u00A0")))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.details[*].field", hasItem("booked_by")));
        mockMvc.perform(post("/api/reservations")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(reservationJson(venueId, futureDate(), "10:00", "11:00", 1, "\u200B")))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.details[*].field", hasItem("purpose")));
    }

    @Test
    void nullCharactersInTextReturnValidationErrors() throws Exception {
        ObjectNode venue = objectMapper.createObjectNode();
        venue.put("name", "测试场地");
        venue.put("location", "测试楼");
        venue.put("capacity", 1);
        venue.put("open_time", "08:00");
        venue.put("close_time", "20:00");
        for (String field : List.of("name", "location")) {
            ObjectNode invalid = venue.deepCopy();
            invalid.put(field, "A\0B");
            mockMvc.perform(post("/api/venues")
                            .contentType(MediaType.APPLICATION_JSON)
                            .content(objectMapper.writeValueAsString(invalid)))
                    .andExpect(status().isBadRequest())
                    .andExpect(jsonPath("$.details[*].field", hasItem(field)));
        }

        long venueId = createVenue(10, "09:00", "18:00");
        ObjectNode reservation = (ObjectNode) objectMapper.readTree(
                reservationJson(venueId, futureDate(), "10:00", "11:00", 1, "活动"));
        for (String field : List.of("booked_by", "purpose")) {
            ObjectNode invalid = reservation.deepCopy();
            invalid.put(field, "A\0B");
            mockMvc.perform(post("/api/reservations")
                            .contentType(MediaType.APPLICATION_JSON)
                            .content(objectMapper.writeValueAsString(invalid)))
                    .andExpect(status().isBadRequest())
                    .andExpect(jsonPath("$.details[*].field", hasItem(field)));
        }
    }

    @Test
    void databaseConstraintsMatchRequiredTextValidation() throws Exception {
        assertEquals(1, jdbcTemplate.queryForObject(
                "SELECT count(*) FROM flyway_schema_history WHERE version = '3' AND success", Integer.class));

        StringBuilder invisible = new StringBuilder();
        for (int codePoint = 1; codePoint <= Character.MAX_CODE_POINT; codePoint++) {
            if (Character.isWhitespace(codePoint) || Character.isSpaceChar(codePoint)
                    || Character.getType(codePoint) == Character.FORMAT) {
                invisible.appendCodePoint(codePoint);
            }
        }
        String blankText = invisible.toString();
        assertFalse(jdbcTemplate.queryForObject(
                "SELECT booking_has_visible_text(?)", Boolean.class, blankText));
        assertTrue(jdbcTemplate.queryForObject(
                "SELECT booking_has_visible_text(?)", Boolean.class, blankText + "场地"));

        for (String blank : List.of("\u00A0", "\u200B", "\uFEFF")) {
            assertThrows(DataIntegrityViolationException.class, () -> jdbcTemplate.update(
                    "INSERT INTO venues (name, location, capacity, open_time, close_time) "
                            + "VALUES (?, '测试楼', 1, TIME '08:00', TIME '20:00')", blank));
            assertThrows(DataIntegrityViolationException.class, () -> jdbcTemplate.update(
                    "INSERT INTO venues (name, location, capacity, open_time, close_time) "
                            + "VALUES ('测试场地', ?, 1, TIME '08:00', TIME '20:00')", blank));
        }

        long venueId = createVenue(10, "09:00", "18:00");
        for (String blank : List.of("\u00A0", "\u200B", "\uFEFF")) {
            assertThrows(DataIntegrityViolationException.class, () -> jdbcTemplate.update(
                    "INSERT INTO reservations (venue_id, booked_by, reservation_date, start_time, "
                            + "end_time, attendee_count, purpose) "
                            + "VALUES (?, ?, CURRENT_DATE + 1, TIME '10:00', TIME '11:00', 1, '活动')",
                    venueId, blank));
            assertThrows(DataIntegrityViolationException.class, () -> jdbcTemplate.update(
                    "INSERT INTO reservations (venue_id, booked_by, reservation_date, start_time, "
                            + "end_time, attendee_count, purpose) "
                            + "VALUES (?, '测试小组', CURRENT_DATE + 1, TIME '10:00', TIME '11:00', 1, ?)",
                    venueId, blank));
        }
    }

    @Test
    void existingV2DataSurvivesBlankConstraintMigration() {
        String schema = "upgrade_probe";
        jdbcTemplate.execute("CREATE SCHEMA " + schema);
        try {
            Flyway.configure()
                    .dataSource(POSTGRES.getJdbcUrl(), POSTGRES.getUsername(), POSTGRES.getPassword())
                    .schemas(schema)
                    .defaultSchema(schema)
                    .locations("classpath:db/migration")
                    .target(MigrationVersion.fromVersion("2"))
                    .load()
                    .migrate();

            Long venueId = jdbcTemplate.queryForObject(
                    "INSERT INTO " + schema + ".venues "
                            + "(name, location, capacity, open_time, close_time) "
                            + "VALUES ('升级前场地', '教学楼', 10, TIME '08:00', TIME '20:00') RETURNING id",
                    Long.class);
            Long reservationId = jdbcTemplate.queryForObject(
                    "INSERT INTO " + schema + ".reservations "
                            + "(venue_id, booked_by, reservation_date, start_time, end_time, attendee_count, purpose) "
                            + "VALUES (?, '测试小组', CURRENT_DATE + 1, TIME '10:00', TIME '11:00', 1, '课程活动') "
                            + "RETURNING id",
                    Long.class, venueId);

            Flyway.configure()
                    .dataSource(POSTGRES.getJdbcUrl(), POSTGRES.getUsername(), POSTGRES.getPassword())
                    .schemas(schema)
                    .defaultSchema(schema)
                    .locations("classpath:db/migration")
                    .load()
                    .migrate();

            assertEquals("升级前场地", jdbcTemplate.queryForObject(
                    "SELECT name FROM " + schema + ".venues WHERE id = ?", String.class, venueId));
            assertEquals("课程活动", jdbcTemplate.queryForObject(
                    "SELECT purpose FROM " + schema + ".reservations WHERE id = ?", String.class,
                    reservationId));
            assertEquals(1, jdbcTemplate.queryForObject(
                    "SELECT count(*) FROM " + schema + ".flyway_schema_history "
                            + "WHERE version = '3' AND success", Integer.class));
            assertThrows(DataIntegrityViolationException.class, () -> jdbcTemplate.update(
                    "INSERT INTO " + schema + ".venues "
                            + "(name, location, capacity, open_time, close_time) "
                            + "VALUES (?, '教学楼', 1, TIME '08:00', TIME '20:00')", "\u200B"));
        } finally {
            jdbcTemplate.execute("DROP SCHEMA " + schema + " CASCADE");
        }
    }

    @Test
    void concurrentIdenticalBookingsProduceOneSuccessAndOneConflict() throws Exception {
        long venueId = createVenue(20, "09:00", "18:00");
        String request = reservationJson(venueId, futureDate(), "14:00", "15:00", 2, "并发活动");
        CountDownLatch ready = new CountDownLatch(2);
        CountDownLatch start = new CountDownLatch(1);
        ExecutorService executor = Executors.newFixedThreadPool(2);
        List<Future<Integer>> futures = new ArrayList<>();
        for (int i = 0; i < 2; i++) {
            futures.add(executor.submit(() -> {
                ready.countDown();
                start.await();
                return mockMvc.perform(post("/api/reservations")
                                .contentType(MediaType.APPLICATION_JSON)
                                .content(request))
                        .andReturn().getResponse().getStatus();
            }));
        }
        ready.await();
        start.countDown();
        List<Integer> statuses = new ArrayList<>();
        for (Future<Integer> future : futures) {
            statuses.add(future.get());
        }
        executor.shutdownNow();

        Collections.sort(statuses);
        assertEquals(List.of(201, 409), statuses);

        String reservations = mockMvc.perform(get("/api/reservations"))
                .andExpect(status().isOk())
                .andReturn().getResponse().getContentAsString();
        long activeMatches = 0;
        for (JsonNode reservation : objectMapper.readTree(reservations)) {
            if (reservation.get("venue_id").asLong() == venueId
                    && "ACTIVE".equals(reservation.get("status").asText())) {
                activeMatches++;
            }
        }
        assertEquals(1, activeMatches);
    }

    @Test
    void healthEndpointReportsDatabaseHealth() throws Exception {
        mockMvc.perform(get("/actuator/health"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.status", is("UP")))
                .andExpect(jsonPath("$.components.db.status", is("UP")));
    }

    private long createVenue(int capacity, String openTime, String closeTime) throws Exception {
        String body = "{\"name\":\"测试场地-" + System.nanoTime()
                + "\",\"location\":\"测试楼\",\"capacity\":" + capacity
                + ",\"open_time\":\"" + openTime + "\",\"close_time\":\"" + closeTime + "\"}";
        String response = mockMvc.perform(post("/api/venues")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(body))
                .andExpect(status().isCreated())
                .andReturn().getResponse().getContentAsString();
        return objectMapper.readTree(response).get("id").asLong();
    }

    private static String futureDate() {
        return LocalDate.now(BUSINESS_ZONE).plusDays(30).toString();
    }

    private static String reservationJson(long venueId, String date, String start, String end,
                                          int attendees, String purpose) {
        return String.format(
                "{\"venue_id\":%d,\"booked_by\":\"测试小组\",\"reservation_date\":\"%s\","
                        + "\"start_time\":\"%s\",\"end_time\":\"%s\",\"attendee_count\":%d,"
                        + "\"purpose\":\"%s\"}",
                venueId, date, start, end, attendees, purpose);
    }
}
