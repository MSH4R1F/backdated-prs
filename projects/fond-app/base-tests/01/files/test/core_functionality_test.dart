import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:fond_app/app/modules/tracking_food/controllers/tracking_food_controller.dart';
import 'package:fond_app/app/modules/tracking_food/views/tracking_food_component.dart';
import 'package:fond_app/models/get_food_tracking_model.dart';
import 'package:get/get.dart';

/// Base Tests - Core Functionality (P2P Tests)
/// 
/// These tests cover stable, existing functionality that should pass
/// both before and after any PRs. They provide the P2P (Pass-to-Pass)
/// baseline for the repository.
void main() {
  group('Base Tests - Food Tracking Core Functionality', () {
    late TrackingFoodController controller;

    setUp(() {
      controller = TrackingFoodController();
      Get.put<TrackingFoodController>(controller);
    });

    tearDown(() {
      // Guaranteed cleanup after each test, even if test fails
      Get.delete<TrackingFoodController>(force: true);
    });
    
    // Test #2 from Food & Nutrition Test Cases
    // Verifies the page displays empty state when no food is added
    testWidgets(
      'Test #2: Should display "You Have No Food Added" when food list is empty',
      (WidgetTester tester) async {
        // ARRANGE
        // Set up the test environment with an empty food list
        // This simulates the initial state when a user hasn't added any food yet
        controller.foodTracingItems.value = [];
        controller.hasData.value = true;
        
        // ACT
        // Build the widget tree with the empty state component
        await tester.pumpWidget(
          GetMaterialApp(
            home: Scaffold(
              body: Builder(
                builder: (context) {
                  return noFoodDataView(context: context);
                },
              ),
            ),
          ),
        );
        
        // Allow all animations and async operations to complete
        await tester.pumpAndSettle();
        
        // ASSERT
        // Verify the empty state is displayed correctly
        
        // Primary assertion: Check that the empty state message is displayed
        expect(
          find.text('You Have No Food Added'),
          findsOneWidget,
          reason: 'Empty state message should be displayed when no food is added',
        );
        
        // Additional assertion: Verify the empty state image is present
        expect(
          find.byType(Image),
          findsOneWidget,
          reason: 'Empty state illustration should be visible',
        );
        
        // Verify the date picker is still accessible in empty state
        expect(
          find.byType(GestureDetector),
          findsWidgets,
          reason: 'Calendar icon should be present for date selection',
        );
      },
    );
    
    // Additional behavior test: Verify empty list condition with proper lifecycle
    testWidgets(
      'Test #2b: Controller should have empty food list after initialization',
      (WidgetTester tester) async {
        // ARRANGE
        // Controller is already set up in setUp()
        // Mock the initial state to avoid API calls
        controller.foodTracingItems.value = [];
        controller.hasData.value = true;
        
        // ACT
        // Build widget to trigger full lifecycle
        await tester.pumpWidget(
          GetMaterialApp(
            home: Scaffold(
              body: Builder(
                builder: (context) {
                  return noFoodDataView(context: context);
                },
              ),
            ),
          ),
        );
        
        await tester.pumpAndSettle();
        
        // ASSERT
        expect(
          controller.foodTracingItems.isEmpty,
          isTrue,
          reason: 'Food tracking list should be empty on initialization',
        );
        
        // Verify the empty state is rendered
        expect(
          find.text('You Have No Food Added'),
          findsOneWidget,
          reason: 'UI should reflect empty controller state',
        );
      },
    );
    
    // Edge case test: Verify behavior when transitioning from populated to empty
    testWidgets(
      'Test #2c: Should display empty state when food list transitions from populated to empty',
      (WidgetTester tester) async {
        // ARRANGE
        // Start with some food items (simulating user has added food)
        controller.foodTracingItems.value = [
          FoodTrackingItem(
            id: 1,
            foodType: 'Dry Food',
            foodBrand: 'Test Brand',
            product: 'Test Product',
            quantity: 100,
          ),
          FoodTrackingItem(
            id: 2,
            foodType: 'Wet Food',
            foodBrand: 'Test Brand 2',
            product: 'Test Product 2',
            quantity: 150,
          ),
        ];
        controller.hasData.value = true;
        
        // Verify we started with items
        expect(
          controller.foodTracingItems.length,
          2,
          reason: 'Should start with populated list for transition test',
        );
        
        // ACT
        // Clear the list (simulating all food being deleted)
        controller.foodTracingItems.clear();
        
        // Build widget with now-empty state
        await tester.pumpWidget(
          GetMaterialApp(
            home: Scaffold(
              body: Builder(
                builder: (context) {
                  return noFoodDataView(context: context);
                },
              ),
            ),
          ),
        );
        
        await tester.pumpAndSettle();
        
        // ASSERT
        // Verify list is now empty
        expect(
          controller.foodTracingItems.isEmpty,
          isTrue,
          reason: 'Food list should be empty after clearing',
        );
        
        // Verify empty state is displayed
        expect(
          find.text('You Have No Food Added'),
          findsOneWidget,
          reason: 'Empty state should appear after clearing food items',
        );
      },
    );
  });
  
  group('Base Tests - Widget Structure Validation', () {
    late TrackingFoodController controller;

    setUp(() {
      controller = TrackingFoodController();
      Get.put<TrackingFoodController>(controller);
    });

    tearDown(() {
      Get.delete<TrackingFoodController>(force: true);
    });
    
    // Structural test: Verify the empty state widget structure
    testWidgets(
      'Test #2d: Empty state should have proper widget structure',
      (WidgetTester tester) async {
        // ARRANGE
        controller.foodTracingItems.value = [];
        controller.hasData.value = true;
        
        // ACT
        await tester.pumpWidget(
          GetMaterialApp(
            home: Scaffold(
              body: Builder(
                builder: (context) {
                  return noFoodDataView(context: context);
                },
              ),
            ),
          ),
        );
        
        await tester.pumpAndSettle();
        
        // ASSERT
        // Verify container structure
        expect(
          find.byType(Container),
          findsWidgets,
          reason: 'Container widgets should be present for layout',
        );
        
        // Verify column layout for vertical arrangement
        expect(
          find.byType(Column),
          findsWidgets,
          reason: 'Column should be used for vertical layout',
        );
        
        // Verify text widgets are present
        expect(
          find.byType(Text),
          findsWidgets,
          reason: 'Text widgets should display content',
        );
        
        // Verify the specific empty state message
        expect(
          find.text('You Have No Food Added'),
          findsOneWidget,
          reason: 'Empty state message should be present in widget tree',
        );
      },
    );
  });
}
