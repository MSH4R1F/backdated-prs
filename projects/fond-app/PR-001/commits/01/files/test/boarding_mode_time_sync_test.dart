import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:fond_app/app/modules/home/controllers/home_controller.dart';
import 'package:get/get.dart';

/// PR Tests - Boarding Mode Time Sync Validation
/// 
/// These tests verify the time synchronization feature for boarding mode.
/// They should FAIL before the PR and PASS after the PR is applied.
/// 
/// Covers Test Cases: TC-6, TC-7, TC-8, TC-11, TC-12 from Boarding Mode test suite
void main() {
  group('PR Tests - Boarding Mode Time Sync Validation', () {
    late HomeController controller;

    setUp(() {
      controller = HomeController();
      Get.put<HomeController>(controller);
    });

    tearDown(() {
      Get.delete<HomeController>(force: true);
    });

    // TC-6: Change mode to boarding mode with time validation
    test(
      'TC-6: Should display start time and end time fields when boarding mode is selected',
      () {
        // ARRANGE
        // Simulate user selecting boarding mode
        const String selectedMode = 'boarding';

        // ACT
        // Set the mode to boarding
        controller.setMode(selectedMode);

        // ASSERT
        // Verify that time fields are required for boarding mode
        expect(controller.currentMode.value, equals('boarding'));
        expect(controller.requiresTimeInput(), isTrue);
        expect(controller.startTime.value, isNotNull);
        expect(controller.endTime.value, isNotNull);
      },
    );

    // TC-7: End time greater than start time validation
    test(
      'TC-7: Should enable "Change Mode" button when end time is greater than start time',
      () {
        // ARRANGE
        final DateTime startTime = DateTime(2024, 5, 30, 10, 0); // 10:00 AM
        final DateTime endTime = DateTime(2024, 5, 30, 14, 0);   // 2:00 PM

        // ACT
        controller.setMode('boarding');
        controller.setBoardingStartTime(startTime);
        controller.setBoardingEndTime(endTime);

        // ASSERT
        expect(controller.isValidTimeRange(), isTrue);
        expect(controller.canChangeModeToBoarding(), isTrue);
        expect(controller.timeValidationError.value, isEmpty);
      },
    );

    // TC-8: Start time greater than end time validation
    test(
      'TC-8: Should show error message when start time is greater than end time',
      () {
        // ARRANGE
        final DateTime startTime = DateTime(2024, 5, 30, 14, 0); // 2:00 PM
        final DateTime endTime = DateTime(2024, 5, 30, 10, 0);   // 10:00 AM (invalid)

        // ACT
        controller.setMode('boarding');
        controller.setBoardingStartTime(startTime);
        controller.setBoardingEndTime(endTime);
        
        // Validate the time range
        final validationResult = controller.validateBoardingTimeRange();

        // ASSERT
        expect(validationResult, isFalse);
        expect(controller.isValidTimeRange(), isFalse);
        expect(controller.canChangeModeToBoarding(), isFalse);
        expect(
          controller.timeValidationError.value,
          equals('Please select valid time'),
        );
      },
    );

    // TC-8 Additional: Equal start and end time validation
    test(
      'TC-8: Should show error when start time equals end time',
      () {
        // ARRANGE
        final DateTime sameTime = DateTime(2024, 5, 30, 12, 0); // 12:00 PM

        // ACT
        controller.setMode('boarding');
        controller.setBoardingStartTime(sameTime);
        controller.setBoardingEndTime(sameTime);

        // ASSERT
        expect(controller.isValidTimeRange(), isFalse);
        expect(
          controller.timeValidationError.value,
          contains('valid time'),
        );
      },
    );

    // TC-11: Start time greater than current time
    test(
      'TC-11: Should keep default mode when boarding start time is in the future',
      () {
        // ARRANGE
        final DateTime currentTime = DateTime.now();
        final DateTime futureStartTime = currentTime.add(const Duration(hours: 2));
        final DateTime futureEndTime = futureStartTime.add(const Duration(hours: 4));

        // ACT
        controller.setMode('boarding');
        controller.setBoardingStartTime(futureStartTime);
        controller.setBoardingEndTime(futureEndTime);
        
        // Trigger mode evaluation based on time
        controller.evaluateCurrentMode();

        // ASSERT
        // Should stay in default mode until start time is reached
        expect(controller.currentMode.value, equals('default'));
        expect(controller.isBoardingModeActive(), isFalse);
      },
    );

    // TC-12: Start time equals current time
    test(
      'TC-12: Should activate boarding mode when start time equals current time',
      () {
        // ARRANGE
        final DateTime currentTime = DateTime.now();
        final DateTime endTime = currentTime.add(const Duration(hours: 4));

        // ACT
        controller.setMode('boarding');
        controller.setBoardingStartTime(currentTime);
        controller.setBoardingEndTime(endTime);
        
        // Trigger mode evaluation
        controller.evaluateCurrentMode();

        // ASSERT
        // Should activate boarding mode immediately
        expect(controller.isBoardingModeActive(), isTrue);
        expect(controller.currentMode.value, equals('boarding'));
      },
    );

    // TC-13: Boarding mode time end detection
    test(
      'TC-13: Should trigger completion screen when boarding mode time ends',
      () {
        // ARRANGE
        final DateTime startTime = DateTime.now().subtract(const Duration(hours: 2));
        final DateTime endTime = DateTime.now().subtract(const Duration(minutes: 1));

        // ACT
        controller.setMode('boarding');
        controller.setBoardingStartTime(startTime);
        controller.setBoardingEndTime(endTime);
        
        // Check if boarding mode should be completed
        controller.evaluateCurrentMode();

        // ASSERT
        expect(controller.isBoardingModeCompleted(), isTrue);
        expect(controller.shouldShowCompletionScreen(), isTrue);
      },
    );

    // Time synchronization accuracy test
    test(
      'Should synchronize boarding mode times with device clock',
      () {
        // ARRANGE
        final DateTime deviceTime = DateTime.now();
        final DateTime startTime = deviceTime.add(const Duration(hours: 1));
        final DateTime endTime = startTime.add(const Duration(hours: 3));

        // ACT
        controller.setMode('boarding');
        controller.setBoardingStartTime(startTime);
        controller.setBoardingEndTime(endTime);
        controller.syncTimeWithDevice();

        // ASSERT
        expect(controller.isTimeSynced(), isTrue);
        expect(controller.lastSyncTime.value, isNotNull);
        expect(
          controller.lastSyncTime.value!.difference(deviceTime).inSeconds,
          lessThan(2),
        );
      },
    );

    // Mode transition test
    test(
      'Should prevent mode changes when boarding mode is active and time is valid',
      () {
        // ARRANGE
        final DateTime startTime = DateTime.now().subtract(const Duration(minutes: 30));
        final DateTime endTime = DateTime.now().add(const Duration(hours: 2));

        // ACT
        controller.setMode('boarding');
        controller.setBoardingStartTime(startTime);
        controller.setBoardingEndTime(endTime);
        controller.evaluateCurrentMode();
        
        // Try to change to walk mode while boarding is active
        final canChangeToWalk = controller.canChangeMode('walk');

        // ASSERT
        expect(controller.isBoardingModeActive(), isTrue);
        expect(canChangeToWalk, isFalse);
        expect(
          controller.modeChangeError.value,
          contains('boarding mode'),
        );
      },
    );

    // Connection section highlighting test (TC-10)
    test(
      'TC-10: Should highlight connection section when boarding mode is active',
      () {
        // ARRANGE
        final DateTime startTime = DateTime.now().subtract(const Duration(minutes: 15));
        final DateTime endTime = DateTime.now().add(const Duration(hours: 3));

        // ACT
        controller.setMode('boarding');
        controller.setBoardingStartTime(startTime);
        controller.setBoardingEndTime(endTime);
        controller.evaluateCurrentMode();

        // ASSERT
        expect(controller.isBoardingModeActive(), isTrue);
        expect(controller.shouldHighlightConnection(), isTrue);
        expect(controller.connectionSectionPriority.value, equals('high'));
      },
    );
  });
}
